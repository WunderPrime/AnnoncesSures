"""Seconde base NoSQL : Neo4j (orientée graphe).

MongoDB stocke les annonces (documents). Neo4j stocke les LIENS entre les comptes :

    (:Vendeur)-[:UTILISE]->(:Telephone)
    (:Vendeur)-[:A_PUBLIE]->(:Annonce)-[:A_POUR_DESCRIPTION]->(:Description)
    (:Annonce)-[:SITUEE_A]->(:Ville)
    (:Utilisateur)-[:A_SIGNALE {motif}]->(:Annonce)

Deux vendeurs qui partagent un téléphone ou une description d'annonce sont reliés.
Le graphe sert à :
  - afficher le réseau d'un vendeur au modérateur ;
  - pénaliser le score d'un vendeur relié (jusqu'à 2 niveaux) à un compte banni ;
  - lister les réseaux de faux comptes sur le tableau de bord.

Neo4j est facultatif : s'il est injoignable, l'application fonctionne sans ces fonctions.
"""
from __future__ import annotations

import logging

from app.config import settings

log = logging.getLogger(__name__)

_driver = None
disponible = False

SCHEMA = [
    "CREATE CONSTRAINT vendeur_id IF NOT EXISTS FOR (v:Vendeur) REQUIRE v.id IS UNIQUE",
    "CREATE CONSTRAINT utilisateur_id IF NOT EXISTS FOR (u:Utilisateur) REQUIRE u.id IS UNIQUE",
    "CREATE CONSTRAINT annonce_id IF NOT EXISTS FOR (a:Annonce) REQUIRE a.id IS UNIQUE",
    "CREATE CONSTRAINT telephone_numero IF NOT EXISTS FOR (t:Telephone) REQUIRE t.numero IS UNIQUE",
    "CREATE CONSTRAINT description_hash IF NOT EXISTS FOR (d:Description) REQUIRE d.hash IS UNIQUE",
    "CREATE CONSTRAINT ville_nom IF NOT EXISTS FOR (v:Ville) REQUIRE v.nom IS UNIQUE",
]


# ------------------------------------------------------------------ connexion
async def connecter() -> bool:
    global _driver, disponible
    try:
        from neo4j import AsyncGraphDatabase

        _driver = AsyncGraphDatabase.driver(
            settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password),
            connection_timeout=3, connection_acquisition_timeout=5)
        await _driver.verify_connectivity()
        for q in SCHEMA:
            await run(q)
        disponible = True
        log.info("Connecté à Neo4j (%s)", settings.neo4j_uri)
    except Exception as e:
        disponible = False
        log.warning("Neo4j indisponible (%s) : fonctions graphe désactivées", e)
    return disponible


async def fermer():
    global _driver, disponible
    if _driver is not None:
        await _driver.close()
    _driver, disponible = None, False


async def run(query: str, **params) -> list[dict]:
    """Exécute une requête Cypher et renvoie les lignes sous forme de dictionnaires."""
    async with _driver.session(database=settings.neo4j_database) as session:
        result = await session.run(query, params)
        return await result.data()


async def _safe(query: str, **params) -> list[dict] | None:
    """Comme run(), mais ne fait jamais planter l'API si Neo4j a un problème."""
    if not disponible:
        return None
    try:
        return await run(query, **params)
    except Exception as e:
        log.warning("Requête Neo4j en échec : %s", e)
        return None


# ------------------------------------------------------------------ écriture
Q_ANNONCE = """
MERGE (v:Vendeur {id: $vendeur_id})
  SET v.nom = $vendeur_nom, v.banni = $banni
MERGE (a:Annonce {id: $id})
  SET a.titre = $titre, a.type = $type, a.prix = $prix, a.statut = $statut, a.score = $score
MERGE (v)-[:A_PUBLIE]->(a)
MERGE (vi:Ville {nom: $ville})
MERGE (a)-[:SITUEE_A]->(vi)
MERGE (d:Description {hash: $description_hash})
MERGE (a)-[:A_POUR_DESCRIPTION]->(d)
WITH v
UNWIND $telephones AS numero
  MERGE (t:Telephone {numero: numero})
  MERGE (v)-[:UTILISE]->(t)
"""


def _params_annonce(annonce: dict, vendeur: dict | None) -> dict:
    vendeur = vendeur or {}
    tels = {vendeur.get("telephone"), (annonce.get("contact") or {}).get("telephone")}
    return {
        "vendeur_id": str(annonce["vendeur"]["_id"]),
        "vendeur_nom": annonce["vendeur"].get("nom", ""),
        "banni": bool((vendeur.get("profil_confiance") or {}).get("banni")),
        "id": str(annonce["_id"]),
        "titre": annonce.get("titre", ""),
        "type": annonce.get("type", ""),
        "prix": float(annonce.get("prix", 0)),
        "statut": annonce.get("statut", ""),
        "score": int((annonce.get("score") or {}).get("global", 0)),
        "ville": annonce.get("ville", ""),
        "description_hash": annonce.get("description_hash", ""),
        "telephones": sorted(t for t in tels if t),
    }


async def sync_annonce(annonce: dict, vendeur: dict | None):
    await _safe(Q_ANNONCE, **_params_annonce(annonce, vendeur))


async def maj_statut(annonce_id, statut: str):
    await _safe("MATCH (a:Annonce {id: $id}) SET a.statut = $statut", id=str(annonce_id), statut=statut)


async def supprimer_annonce(annonce_id):
    await _safe("MATCH (a:Annonce {id: $id}) DETACH DELETE a", id=str(annonce_id))


async def ajouter_signalement(utilisateur: dict, annonce_id, motif: str):
    await _safe("""
        MERGE (u:Utilisateur {id: $uid}) SET u.nom = $nom
        WITH u
        MATCH (a:Annonce {id: $aid})
        MERGE (u)-[s:A_SIGNALE]->(a) SET s.motif = $motif
        """, uid=str(utilisateur["_id"]), nom=utilisateur.get("nom", ""), aid=str(annonce_id), motif=motif)


async def bannir(vendeur_id):
    await _safe("MATCH (v:Vendeur {id: $id}) SET v.banni = true", id=str(vendeur_id))


# ------------------------------------------------------------------ lecture
Q_LIENS_DIRECTS = """
MATCH (v:Vendeur {id: $id})-[:UTILISE]->(t:Telephone)<-[:UTILISE]-(autre:Vendeur)
WHERE autre.id <> $id
RETURN autre.id AS id, autre.nom AS nom, autre.banni AS banni, 'téléphone' AS via, t.numero AS valeur, 1 AS niveau
UNION
MATCH (v:Vendeur {id: $id})-[:A_PUBLIE]->(:Annonce)-[:A_POUR_DESCRIPTION]->(d:Description)
      <-[:A_POUR_DESCRIPTION]-(:Annonce)<-[:A_PUBLIE]-(autre:Vendeur)
WHERE autre.id <> $id
RETURN autre.id AS id, autre.nom AS nom, autre.banni AS banni, 'description copiée' AS via, d.hash AS valeur, 1 AS niveau
"""

# Niveau 2 : les comptes reliés à mes comptes reliés (via un téléphone)
Q_LIENS_NIVEAU2 = """
MATCH (v:Vendeur {id: $id})-[:UTILISE]->(:Telephone)<-[:UTILISE]-(intermediaire:Vendeur)
      -[:UTILISE]->(t:Telephone)<-[:UTILISE]-(autre:Vendeur)
WHERE autre.id <> $id AND intermediaire.id <> $id AND autre.id <> intermediaire.id
RETURN DISTINCT autre.id AS id, autre.nom AS nom, autre.banni AS banni,
       'via ' + intermediaire.nom AS via, t.numero AS valeur, 2 AS niveau
"""


async def reseau_vendeur(vendeur_id) -> dict:
    """Comptes reliés à un vendeur, pour la fiche du modérateur."""
    vid = str(vendeur_id)
    directs = await _safe(Q_LIENS_DIRECTS, id=vid)
    if directs is None:
        return {"disponible": False, "liens": []}
    niveau2 = await _safe(Q_LIENS_NIVEAU2, id=vid) or []
    vus, liens = set(), []
    for l in directs + niveau2:
        cle = (l["id"], l["via"], l["valeur"])
        if cle in vus or (l["niveau"] == 2 and any(x["id"] == l["id"] for x in liens)):
            continue
        vus.add(cle)
        liens.append(l)
    liens.sort(key=lambda l: (not l["banni"], l["niveau"], l["nom"]))   # comptes bannis en premier
    return {"disponible": True, "liens": liens}


Q_BANNIS_LIES_UN = """
MATCH (v:Vendeur {id: $id})-[:UTILISE*2..4]-(b:Vendeur)
WHERE b.banni = true AND b.id <> $id
RETURN count(DISTINCT b) AS n
"""

Q_BANNIS_LIES_TOUS = """
MATCH (b:Vendeur)-[:UTILISE*2..4]-(v:Vendeur)
WHERE b.banni = true AND v.id <> b.id
RETURN v.id AS id, count(DISTINCT b) AS n
"""


async def nb_bannis_lies(vendeur_id) -> int:
    """Nombre de comptes bannis à 1 ou 2 niveaux de ce vendeur (par téléphones partagés)."""
    res = await _safe(Q_BANNIS_LIES_UN, id=str(vendeur_id))
    return int(res[0]["n"]) if res else 0


async def bannis_lies_tous() -> dict[str, int]:
    res = await _safe(Q_BANNIS_LIES_TOUS)
    return {r["id"]: int(r["n"]) for r in res} if res else {}


async def vendeurs_lies(vendeur_id) -> list[str]:
    res = await _safe("""
        MATCH (v:Vendeur {id: $id})-[:UTILISE*2..4]-(autre:Vendeur)
        WHERE autre.id <> $id
        RETURN DISTINCT autre.id AS id
        """, id=str(vendeur_id))
    return [r["id"] for r in res] if res else []


Q_RESEAUX = """
MATCH (t:Telephone)<-[:UTILISE]-(v:Vendeur)
WITH t, count(v) AS nb_comptes,
     sum(CASE WHEN v.banni = true THEN 1 ELSE 0 END) AS nb_bannis,
     collect(v.nom) AS comptes
WHERE nb_comptes >= 3
RETURN t.numero AS telephone, nb_comptes, nb_bannis, comptes
ORDER BY nb_comptes DESC, nb_bannis DESC
LIMIT 10
"""


async def reseaux_fraude() -> list[dict] | None:
    """Numéros partagés par au moins 3 comptes : réseaux probables de faux comptes."""
    res = await _safe(Q_RESEAUX)
    if res is None:
        return None
    for r in res:
        r["comptes"] = r["comptes"][:6]
    return res


async def statistiques() -> dict | None:
    res = await _safe("""
        MATCH (n) WITH labels(n)[0] AS type, count(*) AS nb
        RETURN type, nb ORDER BY type
        """)
    return {r["type"]: r["nb"] for r in res} if res is not None else None


# ------------------------------------------------------------------ synchronisation complète
async def synchroniser(db) -> dict:
    """Reconstruit tout le graphe à partir de MongoDB (après génération des données)."""
    if not disponible:
        return {"disponible": False}
    await run("MATCH (n) DETACH DELETE n")
    utilisateurs = {u["_id"]: u async for u in db.utilisateurs.find()}

    # vendeurs (y compris ceux sans annonce, comme les comptes bannis)
    vendeurs = [{"id": str(u["_id"]), "nom": u.get("nom", ""),
                 "banni": bool((u.get("profil_confiance") or {}).get("banni")),
                 "telephone": u.get("telephone")}
                for u in utilisateurs.values() if u.get("role") == "vendeur"]
    await run("""
        UNWIND $rows AS r
        MERGE (v:Vendeur {id: r.id}) SET v.nom = r.nom, v.banni = r.banni
        WITH v, r WHERE r.telephone IS NOT NULL
        MERGE (t:Telephone {numero: r.telephone})
        MERGE (v)-[:UTILISE]->(t)
        """, rows=vendeurs)

    annonces = await db.annonces.find().to_list(None)
    lots = [_params_annonce(a, utilisateurs.get(a["vendeur"]["_id"])) for a in annonces]
    for i in range(0, len(lots), 200):
        await run("""
            UNWIND $rows AS r
            MERGE (v:Vendeur {id: r.vendeur_id}) SET v.nom = r.vendeur_nom
            MERGE (a:Annonce {id: r.id})
              SET a.titre = r.titre, a.type = r.type, a.prix = r.prix, a.statut = r.statut, a.score = r.score
            MERGE (v)-[:A_PUBLIE]->(a)
            MERGE (vi:Ville {nom: r.ville})
            MERGE (a)-[:SITUEE_A]->(vi)
            MERGE (d:Description {hash: r.description_hash})
            MERGE (a)-[:A_POUR_DESCRIPTION]->(d)
            WITH v, r
            UNWIND r.telephones AS numero
              MERGE (t:Telephone {numero: numero})
              MERGE (v)-[:UTILISE]->(t)
            """, rows=lots[i:i + 200])

    sigs = []
    async for s in db.signalements.find():
        u = utilisateurs.get(s["auteur_id"], {})
        sigs.append({"uid": str(s["auteur_id"]), "nom": u.get("nom", ""), "aid": str(s["annonce_id"]), "motif": s["motif"]})
    if sigs:
        await run("""
            UNWIND $rows AS r
            MERGE (u:Utilisateur {id: r.uid}) SET u.nom = r.nom
            WITH u, r
            MATCH (a:Annonce {id: r.aid})
            MERGE (u)-[s:A_SIGNALE]->(a) SET s.motif = r.motif
            """, rows=sigs)
    return {"disponible": True, **(await statistiques() or {})}
