from fastapi import APIRouter, Depends

from app import graph
from app.db import get_db
from app.security import exiger_role

router = APIRouter(prefix="/stats", tags=["Statistiques"])


@router.get("/resume")
async def resume(_: dict = Depends(exiger_role("moderateur"))):
    """Tout le dashboard en UNE agrégation grâce à $facet."""
    db = get_db()
    pipeline = [{"$facet": {
        "par_statut": [{"$group": {"_id": "$statut", "n": {"$sum": 1}}}, {"$sort": {"n": -1}}],
        "par_type": [
            {"$group": {"_id": "$type", "n": {"$sum": 1},
                        "suspectes": {"$sum": {"$cond": [{"$in": ["$statut", ["a_verifier", "bloquee", "rejetee"]]}, 1, 0]}},
                        "score_moyen": {"$avg": "$score.global"}}},
            {"$sort": {"_id": 1}}],
        "villes_a_risque": [
            {"$group": {"_id": "$ville", "n": {"$sum": 1},
                        "suspectes": {"$sum": {"$cond": [{"$in": ["$statut", ["a_verifier", "bloquee", "rejetee"]]}, 1, 0]}},
                        "score_moyen": {"$avg": "$score.global"}}},
            {"$match": {"n": {"$gte": 5}}},
            {"$set": {"taux_suspectes": {"$divide": ["$suspectes", "$n"]}}},
            {"$sort": {"taux_suspectes": -1}}, {"$limit": 10}],
        "distribution_scores": [
            {"$bucket": {"groupBy": "$score.global", "boundaries": [0, 20, 40, 60, 70, 80, 90, 101],
                         "default": "autre", "output": {"n": {"$sum": 1}}}}],
        "segments_a_risque": [
            {"$group": {"_id": "$segment", "score_moyen": {"$avg": "$score.global"}, "n": {"$sum": 1}}},
            {"$match": {"n": {"$gte": 5}}}, {"$sort": {"score_moyen": 1}}, {"$limit": 8}],
        "raisons_frequentes": [
            {"$unwind": "$score.raisons"},
            # Regroupe les raisons qui ne diffèrent que par un chiffre ou une ville
            {"$set": {"r": "$score.raisons"}},
            {"$set": {"raison": {"$switch": {"branches": [
                {"case": {"$regexMatch": {"input": "$r", "regex": "^prix .*sous la médiane"}}, "then": "prix très inférieur à la médiane"},
                {"case": {"$regexMatch": {"input": "$r", "regex": "^prix .*supérieur"}}, "then": "prix anormalement élevé"},
                {"case": {"$regexMatch": {"input": "$r", "regex": "^salaire"}}, "then": "salaire anormalement élevé"},
                {"case": {"$regexMatch": {"input": "$r", "regex": "^compte"}}, "then": "compte récent"},
                {"case": {"$regexMatch": {"input": "$r", "regex": "^numéro de téléphone partagé"}}, "then": "téléphone partagé entre plusieurs comptes"},
                {"case": {"$regexMatch": {"input": "$r", "regex": "^vendeur déjà signalé"}}, "then": "vendeur déjà signalé"},
                {"case": {"$regexMatch": {"input": "$r", "regex": "^vendeur avec"}}, "then": "vendeur avec annonces rejetées"},
                {"case": {"$regexMatch": {"input": "$r", "regex": "^annonce signalée"}}, "then": "annonce signalée par des utilisateurs"},
                {"case": {"$regexMatch": {"input": "$r", "regex": "^le modèle IA"}}, "then": "modèle IA : fraude probable"},
                {"case": {"$regexMatch": {"input": "$r", "regex": "^pas assez"}}, "then": "pas assez d'annonces comparables"},
            ], "default": {"$trim": {"input": {"$arrayElemAt": [{"$split": ["$r", " ("]}, 0]}}}}}}},
            {"$group": {"_id": "$raison", "n": {"$sum": 1}}},
            {"$sort": {"n": -1}}, {"$limit": 10}],
        "total": [{"$count": "n"}],
    }}]
    res = (await db.annonces.aggregate(pipeline).to_list(1))[0]
    res["total"] = res["total"][0]["n"] if res["total"] else 0

    res["motifs_signalement"] = await db.signalements.aggregate([
        {"$group": {"_id": "$motif", "n": {"$sum": 1}}}, {"$sort": {"n": -1}}]).to_list(None)

    res["utilisateurs"] = await db.utilisateurs.aggregate([
        {"$group": {"_id": "$role", "n": {"$sum": 1},
                    "bannis": {"$sum": {"$cond": ["$profil_confiance.banni", 1, 0]}}}}]).to_list(None)

    res["decisions"] = await db.decisions_moderation.aggregate([
        {"$group": {"_id": "$decision", "n": {"$sum": 1}}}]).to_list(None)
    return res


@router.get("/reseaux")
async def reseaux(_: dict = Depends(exiger_role("moderateur"))):
    """Réseaux de faux comptes : numéros partagés par au moins 3 vendeurs (Neo4j)."""
    res = await graph.reseaux_fraude()
    return {"disponible": res is not None, "reseaux": res or [], "graphe": await graph.statistiques()}
