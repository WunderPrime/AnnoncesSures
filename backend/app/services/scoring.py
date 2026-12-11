"""Moteur de score de fiabilité.

score_global = 0.35 * prix + 0.35 * texte + 0.30 * vendeur   (0 = très suspect, 100 = fiable)

Chaque sous-score renvoie aussi des « raisons » lisibles, stockées dans l'annonce
pour que le modérateur (et le jury) comprennent la décision.

Deux façons de calculer :
- calculer_score(db, annonce, vendeur)  -> une annonce (publication / modification / signalement)
- rescorer_tout(db)                      -> toutes les annonces en lot (après génération des données
                                            ou réentraînement du modèle), avec peu de requêtes.
"""
from __future__ import annotations

import hashlib
import logging
import re
import statistics
import unicodedata
from datetime import datetime
from pathlib import Path

from pymongo import UpdateOne
from pymongo.errors import OperationFailure

from app import graph
from app.config import settings
from app.utils import maintenant

log = logging.getLogger(__name__)

STATUTS_VISIBLES = ["publiee", "a_verifier"]
MIN_COMPARABLES = 5


# ---------------------------------------------------------------- outils texte
def normaliser(texte: str) -> str:
    texte = unicodedata.normalize("NFD", texte or "")
    texte = "".join(c for c in texte if unicodedata.category(c) != "Mn")
    texte = texte.replace("’", "'")
    return re.sub(r"\s+", " ", texte.lower()).strip()


def hash_description(description: str) -> str:
    return hashlib.sha1(normaliser(description).encode()).hexdigest()


def champs_derives(annonce: dict) -> dict:
    """Champs dénormalisés stockés dans l'annonce pour accélérer le scoring.

    segment  : groupe de comparaison des prix (ex. 'vente/voiture', 'emploi/CDI', 'location')
    prix_ref : prix comparable (pour une location : prix par pièce)
    """
    attributs = annonce.get("attributs") or {}
    type_ = annonce["type"]
    if type_ == "vente":
        # Une Dacia ne se compare pas à une Golf, ni un frigo à une TV
        segment = f"vente/{attributs.get('categorie', 'autre')}"
        precision = attributs.get("marque") or attributs.get("article")
        if precision:
            segment += f"/{precision}"
    elif type_ == "emploi":
        segment = f"emploi/{attributs.get('contrat', 'autre')}"
    else:
        segment = "location"

    prix_ref = float(annonce["prix"])
    pieces = attributs.get("pieces")
    if type_ == "location" and isinstance(pieces, (int, float)) and pieces > 0:
        prix_ref = prix_ref / pieces

    return {
        "segment": segment,
        "prix_ref": prix_ref,
        "description_hash": hash_description(annonce.get("description", "")),
    }


# ---------------------------------------------------------------- modèle IA (optionnel)
_modele = None
_modele_mtime: float | None = None


def charger_modele():
    """Charge le modèle texte s'il existe. Se recharge si le fichier a changé."""
    global _modele, _modele_mtime
    chemin = Path(settings.model_path)
    if not chemin.exists():
        _modele, _modele_mtime = None, None
        return None
    mtime = chemin.stat().st_mtime
    if _modele is not None and mtime == _modele_mtime:
        return _modele
    try:
        import joblib

        _modele = joblib.load(chemin)
        _modele_mtime = mtime
        log.info("Modèle texte chargé : %s", chemin)
    except Exception as e:  # sklearn absent, fichier corrompu, version différente...
        log.warning("Impossible de charger le modèle texte (%s) : score texte par règles seulement", e)
        _modele = None
    return _modele


def texte_pour_modele(annonce: dict) -> str:
    return f"{annonce.get('titre', '')} . {annonce.get('description', '')}"


def probas_fraude(annonces: list[dict]) -> list[float] | None:
    modele = charger_modele()
    if modele is None or not annonces:
        return None
    try:
        return [float(p) for p in modele.predict_proba([texte_pour_modele(a) for a in annonces])[:, 1]]
    except Exception as e:
        log.warning("Erreur du modèle texte : %s", e)
        return None


# ---------------------------------------------------------------- sous-score PRIX
def score_prix(annonce: dict, prix_ref: float, segment: str, mediane: float | None) -> tuple[int, list[str]]:
    if mediane is None or mediane <= 0:
        return 70, [f"pas assez d'annonces comparables ({segment}) pour juger le prix"]

    if annonce["type"] != "emploi" and annonce["prix"] == 0:
        return 30, ["prix à 0"]

    ratio = prix_ref / mediane
    lieu = f"{segment}, {annonce.get('ville', '?')}"

    if annonce["type"] == "emploi":
        if ratio > 2.5:
            return 20, [f"salaire {ratio:.1f}× supérieur à la médiane ({lieu})"]
        if ratio > 1.8:
            return 55, [f"salaire {ratio:.1f}× supérieur à la médiane ({lieu})"]
        return 100, []

    ecart = round((1 - ratio) * 100)
    if ratio < 0.3:
        return 5, [f"prix {ecart} % sous la médiane ({lieu})"]
    if ratio < 0.5:
        return 25, [f"prix {ecart} % sous la médiane ({lieu})"]
    if ratio < 0.7:
        return 60, [f"prix {ecart} % sous la médiane ({lieu})"]
    if ratio > 4:
        return 60, [f"prix {ratio:.1f}× supérieur à la médiane ({lieu})"]
    return 100, []


# ---------------------------------------------------------------- sous-score TEXTE
REGLES_TEXTE = [
    (r"western ?union|moneygram", 35, "transfert d'argent anonyme demandé (Western Union / MoneyGram)"),
    (r"\bavance\b|d'avance|a l'avance|acompte", 20, "paiement à l'avance demandé"),
    (r"virement.{0,25}avant|avant (la |toute )?visite|sans visite", 20, "paiement avant visite / sans visite"),
    (r"frais (de |d')(dossier|reservation|formation|inscription|traitement)", 25, "frais demandés au client / candidat"),
    (r"whatsapp uniquement|uniquement (par |sur )?whatsapp|seulement (par |sur )?whatsapp", 15, "contact uniquement par WhatsApp"),
    (r"\b(cin|carte nationale|passeport|rib)\b", 15, "demande de documents personnels"),
    (r"(je suis|je vis|je travaille|actuellement) a l'etranger", 20, "vendeur déclaré à l'étranger"),
    (r"argent facile|gains? rapides?|revenus? garantis?|100 ?% garanti|sans effort", 25, "promesse de gains faciles"),
    (r"bitcoin|crypto|usdt|carte cadeau", 20, "paiement en crypto / carte cadeau"),
    (r"\burgent\b|tres vite|premier arrive", 5, "pression / urgence"),
]
REGLES_COMPILEES = [(re.compile(p), poids, raison) for p, poids, raison in REGLES_TEXTE]


def score_texte(annonce: dict, doublon: bool, proba_ml: float | None) -> tuple[int, list[str]]:
    texte_brut = f"{annonce.get('titre', '')} {annonce.get('description', '')}"
    texte = normaliser(texte_brut)
    score, raisons = 100, []

    for regex, poids, raison in REGLES_COMPILEES:
        if regex.search(texte):
            score -= poids
            raisons.append(raison)

    contact = annonce.get("contact") or {}
    if contact.get("whatsapp_uniquement") and "contact uniquement par WhatsApp" not in raisons:
        score -= 10
        raisons.append("contact uniquement par WhatsApp")

    if len(annonce.get("description", "")) < 60:
        score -= 10
        raisons.append("description très courte")

    lettres = [c for c in texte_brut if c.isalpha()]
    if lettres and sum(c.isupper() for c in lettres) / len(lettres) > 0.3:
        score -= 10
        raisons.append("abus de majuscules")
    if "!!!" in texte_brut:
        score -= 5

    if doublon:
        score -= 30
        raisons.append("description identique à une annonce d'un autre vendeur")

    score = max(0, score)

    if proba_ml is not None:
        score_ml = round(100 * (1 - proba_ml))
        score = round(0.5 * score + 0.5 * score_ml)
        if proba_ml >= 0.5:
            raisons.append(f"le modèle IA estime la probabilité de fraude à {round(proba_ml * 100)} %")

    return max(0, min(100, score)), raisons


# ---------------------------------------------------------------- sous-score VENDEUR
def score_vendeur(vendeur: dict | None, nb_autres_comptes_meme_tel: int,
                  nb_bannis_lies: int = 0) -> tuple[int, list[str]]:
    if vendeur is None:
        return 30, ["vendeur introuvable"]
    p = vendeur.get("profil_confiance") or {}
    if p.get("banni"):
        return 0, ["vendeur banni"]

    score, raisons = 100, []

    inscription = p.get("date_inscription") or vendeur.get("cree_le")
    if isinstance(inscription, datetime):
        age = (maintenant() - inscription).days
        if age < 2:
            score -= 30
            raisons.append("compte créé il y a moins de 2 jours")
        elif age < 14:
            score -= 15
            raisons.append(f"compte récent ({age} jours)")

    if not p.get("telephone_verifie"):
        score -= 15
        raisons.append("téléphone non vérifié")
    if not p.get("email_verifie"):
        score -= 10
        raisons.append("email non vérifié")

    rejetees = p.get("nb_annonces_rejetees", 0)
    if rejetees:
        score -= min(45, 15 * rejetees)
        raisons.append(f"vendeur avec {rejetees} annonce(s) déjà rejetée(s)")

    signalements = p.get("nb_signalements_recus", 0)
    if signalements:
        score -= min(30, 4 * signalements)
        raisons.append(f"vendeur déjà signalé {signalements} fois")

    if nb_autres_comptes_meme_tel >= 1:
        score -= 25
        raisons.append(f"numéro de téléphone partagé avec {nb_autres_comptes_meme_tel} autre(s) compte(s)")

    # Neo4j : compte relié (téléphones partagés, jusqu'à 2 niveaux) à un compte banni
    if nb_bannis_lies >= 1:
        score -= 35
        raisons.append(f"relié à {nb_bannis_lies} compte(s) banni(s) dans le réseau (Neo4j)")

    return max(0, score), raisons


# ---------------------------------------------------------------- combinaison + statut
def combiner(annonce: dict, sp, st, sv) -> tuple[dict, str]:
    (s_prix, r_prix), (s_texte, r_texte), (s_vendeur, r_vendeur) = sp, st, sv
    global_ = round(
        settings.poids_prix * s_prix + settings.poids_texte * s_texte + settings.poids_vendeur * s_vendeur
    )
    raisons = r_prix + r_texte + r_vendeur
    nb_sig = annonce.get("nb_signalements", 0)
    statut_actuel = annonce.get("statut")

    if statut_actuel in ("rejetee", "expiree"):
        statut = statut_actuel
    elif annonce.get("valide_manuellement"):
        # Validée par un modérateur : reste publiée sauf nouvelle vague de signalements
        deja = annonce.get("signalements_a_validation", 0)
        if nb_sig - deja >= settings.signalements_blocage:
            statut = "bloquee"
            raisons.append(f"annonce signalée {nb_sig - deja} fois depuis la validation")
        else:
            statut = "publiee"
    else:
        if global_ >= settings.seuil_publication:
            statut = "publiee"
        elif global_ >= settings.seuil_blocage:
            statut = "a_verifier"
        else:
            statut = "bloquee"

        # Signaux forts : un texte d'arnaque caractérisé, ou un prix aberrant + texte douteux
        if statut != "bloquee" and (s_texte <= 20 or (s_prix <= 5 and s_texte < 70)):
            statut = "bloquee"
            raisons.append("signaux de fraude forts")
        if statut == "publiee" and min(s_prix, s_texte, s_vendeur) < 20:
            statut = "a_verifier"
            raisons.append("un des critères est très suspect")
        if nb_sig >= settings.signalements_blocage:
            statut = "bloquee"
            raisons.append(f"annonce signalée {nb_sig} fois")
        elif nb_sig >= 2 and statut == "publiee":
            statut = "a_verifier"
            raisons.append(f"annonce signalée {nb_sig} fois")

    score = {
        "global": global_,
        "prix": s_prix,
        "texte": s_texte,
        "vendeur": s_vendeur,
        "raisons": raisons,
        "version_modele": "regles+ml" if charger_modele() is not None else "regles",
        "calcule_le": maintenant(),
    }
    return score, statut


# ---------------------------------------------------------------- calcul unitaire
async def mediane_prix(db, segment: str, ville: str) -> float | None:
    """Médiane de prix_ref via $median (MongoDB >= 7.0), avec repli Python sinon."""
    for filtre in ({"segment": segment, "ville": ville}, {"segment": segment}):
        filtre = {**filtre, "statut": {"$nin": ["rejetee", "bloquee"]}}
        pipeline = [
            {"$match": filtre},
            {"$group": {"_id": None, "n": {"$sum": 1},
                        "mediane": {"$median": {"input": "$prix_ref", "method": "approximate"}}}},
        ]
        try:
            res = await db.annonces.aggregate(pipeline).to_list(1)
            if res and res[0]["n"] >= MIN_COMPARABLES:
                return res[0]["mediane"]
        except OperationFailure:  # MongoDB < 7.0 : pas de $median
            valeurs = [d["prix_ref"] async for d in db.annonces.find(filtre, {"prix_ref": 1})]
            if len(valeurs) >= MIN_COMPARABLES:
                return statistics.median(valeurs)
    return None


def _telephones(annonce: dict, vendeur: dict | None) -> list[str]:
    tels = {(vendeur or {}).get("telephone"), (annonce.get("contact") or {}).get("telephone")}
    return [t for t in tels if t]


async def calculer_score(db, annonce: dict, vendeur: dict | None) -> dict:
    """Renvoie les champs à $set sur l'annonce (score, statut, champs dérivés)."""
    derives = champs_derives(annonce)
    annonce = {**annonce, **derives}
    vid = (vendeur or {}).get("_id")

    mediane = await mediane_prix(db, derives["segment"], annonce["ville"])

    doublon = await db.annonces.count_documents(
        {"description_hash": derives["description_hash"], "vendeur._id": {"$ne": vid}}, limit=1
    ) > 0

    tels = _telephones(annonce, vendeur)
    autres = set()
    if tels:
        autres |= set(await db.utilisateurs.distinct("_id", {"telephone": {"$in": tels}, "_id": {"$ne": vid}}))
        autres |= set(await db.annonces.distinct(
            "vendeur._id", {"contact.telephone": {"$in": tels}, "vendeur._id": {"$ne": vid}}))

    probas = probas_fraude([annonce])
    nb_bannis = await graph.nb_bannis_lies(vid) if vid is not None else 0
    score, statut = combiner(
        annonce,
        score_prix(annonce, derives["prix_ref"], derives["segment"], mediane),
        score_texte(annonce, doublon, probas[0] if probas else None),
        score_vendeur(vendeur, len(autres), nb_bannis),
    )
    return {**derives, "score": score, "statut": statut}


async def rescorer_annonce(db, annonce_id) -> dict | None:
    annonce = await db.annonces.find_one({"_id": annonce_id})
    if not annonce:
        return None
    vendeur = await db.utilisateurs.find_one({"_id": annonce["vendeur"]["_id"]})
    maj = await calculer_score(db, annonce, vendeur)
    await db.annonces.update_one({"_id": annonce_id}, {"$set": maj})
    return {**annonce, **maj}


# ---------------------------------------------------------------- calcul en lot
async def rescorer_tout(db, filtre: dict | None = None) -> int:
    """Recalcule le score de toutes les annonces en ~6 requêtes + 1 bulk_write."""
    filtre = filtre or {}
    annonces = await db.annonces.find(filtre).to_list(None)
    if not annonces:
        return 0

    # 1) champs dérivés
    for a in annonces:
        a.update(champs_derives(a))
    await db.annonces.bulk_write(
        [UpdateOne({"_id": a["_id"]}, {"$set": {k: a[k] for k in ("segment", "prix_ref", "description_hash")}})
         for a in annonces], ordered=False)

    # 2) médianes par (segment, ville) puis par segment — une agrégation chacune
    base = {"statut": {"$nin": ["rejetee", "bloquee"]}}

    async def medianes(cle):
        pipeline = [{"$match": base},
                    {"$group": {"_id": cle, "n": {"$sum": 1},
                                "mediane": {"$median": {"input": "$prix_ref", "method": "approximate"}}}}]
        try:
            res = await db.annonces.aggregate(pipeline).to_list(None)
        except OperationFailure:
            pipeline[1]["$group"] = {"_id": cle, "valeurs": {"$push": "$prix_ref"}}
            res = await db.annonces.aggregate(pipeline).to_list(None)
            for r in res:
                r["n"], r["mediane"] = len(r["valeurs"]), statistics.median(r["valeurs"])
        out = {}
        for r in res:
            if r["n"] >= MIN_COMPARABLES:
                k = (r["_id"]["segment"], r["_id"]["ville"]) if isinstance(r["_id"], dict) else r["_id"]
                out[k] = r["mediane"]
        return out

    med_ville = await medianes({"segment": "$segment", "ville": "$ville"})
    med_segment = await medianes("$segment")

    # 3) doublons : hash -> ensemble des vendeurs
    vendeurs_par_hash: dict[str, set] = {}
    async for r in db.annonces.aggregate(
            [{"$group": {"_id": "$description_hash", "vendeurs": {"$addToSet": "$vendeur._id"}}}]):
        vendeurs_par_hash[r["_id"]] = set(r["vendeurs"])

    # 4) téléphones -> ensemble des comptes qui les utilisent
    utilisateurs = {u["_id"]: u async for u in db.utilisateurs.find()}
    comptes_par_tel: dict[str, set] = {}
    for u in utilisateurs.values():
        if u.get("telephone"):
            comptes_par_tel.setdefault(u["telephone"], set()).add(u["_id"])
    async for r in db.annonces.aggregate([
            {"$match": {"contact.telephone": {"$type": "string"}}},
            {"$group": {"_id": "$contact.telephone", "vendeurs": {"$addToSet": "$vendeur._id"}}}]):
        comptes_par_tel.setdefault(r["_id"], set()).update(r["vendeurs"])

    # 5) modèle IA en une seule passe ; liens vers des comptes bannis (Neo4j) en une requête
    probas = probas_fraude(annonces) or [None] * len(annonces)
    bannis_lies = await graph.bannis_lies_tous()

    # 6) calcul + écriture en lot
    ops = []
    for a, proba in zip(annonces, probas):
        vendeur = utilisateurs.get(a["vendeur"]["_id"])
        vid = a["vendeur"]["_id"]
        mediane = med_ville.get((a["segment"], a["ville"]), med_segment.get(a["segment"]))
        doublon = bool(vendeurs_par_hash.get(a["description_hash"], set()) - {vid})
        autres = set()
        for t in _telephones(a, vendeur):
            autres |= comptes_par_tel.get(t, set())
        autres.discard(vid)

        score, statut = combiner(
            a,
            score_prix(a, a["prix_ref"], a["segment"], mediane),
            score_texte(a, doublon, proba),
            score_vendeur(vendeur, len(autres), bannis_lies.get(str(vid), 0)),
        )
        ops.append(UpdateOne({"_id": a["_id"]}, {"$set": {"score": score, "statut": statut}}))

    for i in range(0, len(ops), 500):
        await db.annonces.bulk_write(ops[i:i + 500], ordered=False)
    return len(ops)
