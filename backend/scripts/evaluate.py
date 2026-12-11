"""Évalue le moteur de scoring en comparant le statut attribué à la vérité terrain (`est_fausse`).

Usage (depuis backend/) :
    python -m scripts.evaluate

Deux lectures :
  - « détectée » = annonce envoyée en modération (a_verifier) ou bloquée
  - « bloquée »  = annonce bloquée automatiquement

Si un modèle a été entraîné, les résultats sont aussi donnés sur le seul jeu de test du modèle
(annonces que le modèle n'a jamais vues), ce qui est l'évaluation honnête à présenter.
"""
import asyncio
import json
from pathlib import Path

from bson import ObjectId

from app.config import settings
from app.db import get_db


def metriques(docs, positifs):
    vp = sum(1 for d in docs if d["est_fausse"] and d["statut"] in positifs)
    fn = sum(1 for d in docs if d["est_fausse"] and d["statut"] not in positifs)
    fp = sum(1 for d in docs if not d["est_fausse"] and d["statut"] in positifs)
    vn = sum(1 for d in docs if not d["est_fausse"] and d["statut"] not in positifs)
    precision = vp / (vp + fp) if vp + fp else 0
    rappel = vp / (vp + fn) if vp + fn else 0
    f1 = 2 * precision * rappel / (precision + rappel) if precision + rappel else 0
    return vp, fn, fp, vn, precision, rappel, f1


def afficher(titre, docs):
    print(f"\n=== {titre} ({len(docs)} annonces, {sum(d['est_fausse'] for d in docs)} fausses) ===")
    for nom, positifs in (("détectée (à vérifier + bloquée)", {"a_verifier", "bloquee", "rejetee"}),
                          ("bloquée automatiquement", {"bloquee", "rejetee"})):
        vp, fn, fp, vn, p, r, f1 = metriques(docs, positifs)
        print(f"\n  Critère : {nom}")
        print(f"    Fraudes attrapées     : {vp}/{vp + fn}   (rappel {r:.1%})")
        print(f"    Fausses alertes       : {fp}/{fp + vn} vraies annonces   (précision {p:.1%})")
        print(f"    F1                    : {f1:.3f}")

    fausses = [d["score"]["global"] for d in docs if d["est_fausse"]]
    vraies = [d["score"]["global"] for d in docs if not d["est_fausse"]]
    if fausses and vraies:
        print(f"\n  Score moyen : vraies {sum(vraies) / len(vraies):.1f}  |  fausses {sum(fausses) / len(fausses):.1f}")


async def main():
    docs = await get_db().annonces.find(
        {"est_fausse": {"$exists": True}}, {"est_fausse": 1, "statut": 1, "score.global": 1}
    ).to_list(None)
    if not docs:
        print("Aucune donnée : lancez  python -m scripts.generate_data")
        return
    afficher("Toutes les annonces", docs)

    fichier = Path(settings.model_path).parent / "test_ids.json"
    if Path(settings.model_path).exists() and fichier.exists():
        ids = {ObjectId(i) for i in json.loads(fichier.read_text())}
        afficher("Jeu de test du modèle IA uniquement (évaluation honnête)", [d for d in docs if d["_id"] in ids])

    # Fraudes ratées : utile pour discuter des limites en soutenance
    ratees = await get_db().annonces.find(
        {"est_fausse": True, "statut": "publiee"}, {"titre": 1, "prix": 1, "score": 1}).to_list(5)
    if ratees:
        print("\nExemples de fraudes non détectées :")
        for a in ratees:
            print(f"  - {a['titre'][:60]:<60} score {a['score']['global']}  raisons: {a['score']['raisons'][:2]}")


if __name__ == "__main__":
    asyncio.run(main())
