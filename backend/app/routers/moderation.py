import asyncio
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from pymongo.errors import OperationFailure

from app import graph
from app.db import get_db
from app.schemas import DecisionIn
from app.services.scoring import STATUTS_VISIBLES, rescorer_tout
from app.security import exiger_role, utilisateur_depuis_token
from app.utils import PROJECTION_PUBLIQUE, maintenant, oid, serialiser

log = logging.getLogger(__name__)
router = APIRouter(prefix="/moderation", tags=["Modération"])

STATUTS_FILE = ["a_verifier", "bloquee"]


@router.get("/file")
async def file_moderation(
    statut: str | None = Query(None, description="a_verifier ou bloquee"),
    limite: int = Query(50, ge=1, le=200),
    _: dict = Depends(exiger_role("moderateur")),
):
    """Annonces à traiter, les plus risquées d'abord (index {statut, score.global})."""
    statuts = [statut] if statut in STATUTS_FILE else STATUTS_FILE
    docs = await get_db().annonces.find(
        {"statut": {"$in": statuts}}, PROJECTION_PUBLIQUE
    ).sort([("score.global", 1), ("nb_signalements", -1)]).limit(limite).to_list(limite)
    total = await get_db().annonces.count_documents({"statut": {"$in": statuts}})
    return {"total": total, "annonces": serialiser(docs)}


@router.get("/annonces/{annonce_id}")
async def detail(annonce_id: str, _: dict = Depends(exiger_role("moderateur"))):
    """Annonce + vendeur + signalements + historique, en une seule agrégation ($lookup)."""
    pipeline = [
        {"$match": {"_id": oid(annonce_id)}},
        {"$lookup": {"from": "utilisateurs", "localField": "vendeur._id", "foreignField": "_id",
                     "as": "vendeur_complet",
                     "pipeline": [{"$project": {"mot_de_passe_hash": 0}}]}},
        {"$lookup": {"from": "signalements", "localField": "_id", "foreignField": "annonce_id",
                     "as": "signalements", "pipeline": [{"$sort": {"cree_le": -1}}]}},
        {"$lookup": {"from": "decisions_moderation", "localField": "_id", "foreignField": "annonce_id",
                     "as": "historique", "pipeline": [{"$sort": {"cree_le": -1}}]}},
        {"$lookup": {"from": "annonces", "localField": "vendeur._id", "foreignField": "vendeur._id",
                     "as": "autres_annonces",
                     "pipeline": [{"$project": {"titre": 1, "statut": 1, "score.global": 1}},
                                  {"$limit": 20}]}},
        {"$set": {"vendeur_complet": {"$first": "$vendeur_complet"}}},
        {"$project": PROJECTION_PUBLIQUE},
    ]
    res = await get_db().annonces.aggregate(pipeline).to_list(1)
    if not res:
        raise HTTPException(status_code=404, detail="Annonce introuvable")
    doc = res[0]
    doc["autres_annonces"] = [a for a in doc["autres_annonces"] if a["_id"] != doc["_id"]]
    return serialiser(doc)


@router.post("/annonces/{annonce_id}/decision")
async def decider(annonce_id: str, data: DecisionIn, moderateur: dict = Depends(exiger_role("moderateur"))):
    db = get_db()
    annonce = await db.annonces.find_one({"_id": oid(annonce_id)})
    if not annonce:
        raise HTTPException(status_code=404, detail="Annonce introuvable")
    vendeur_id = annonce["vendeur"]["_id"]

    if data.decision == "valider":
        await db.annonces.update_one({"_id": annonce["_id"]}, {"$set": {
            "statut": "publiee",
            "valide_manuellement": True,
            "signalements_a_validation": annonce.get("nb_signalements", 0),
        }})
    else:
        await db.annonces.update_one({"_id": annonce["_id"]}, {"$set": {"statut": "rejetee"}})
        if annonce["statut"] != "rejetee":
            await db.utilisateurs.update_one(
                {"_id": vendeur_id}, {"$inc": {"profil_confiance.nb_annonces_rejetees": 1}})

    await graph.maj_statut(annonce["_id"], "publiee" if data.decision == "valider" else "rejetee")

    nb_bloquees = 0
    nb_rescorees = 0
    if data.bannir_vendeur:
        await db.utilisateurs.update_one({"_id": vendeur_id}, {"$set": {"profil_confiance.banni": True}})
        res = await db.annonces.update_many(
            {"vendeur._id": vendeur_id, "statut": {"$in": ["publiee", "a_verifier"]}},
            {"$set": {"statut": "bloquee"}, "$push": {"score.raisons": "vendeur banni par un modérateur"}})
        nb_bloquees = res.modified_count
        # Neo4j : les comptes reliés au vendeur banni sont réévalués
        await graph.bannir(vendeur_id)
        lies = [oid(x) for x in await graph.vendeurs_lies(vendeur_id)]
        if lies:
            nb_rescorees = await rescorer_tout(db, {"vendeur._id": {"$in": lies}, "statut": {"$in": STATUTS_VISIBLES}})

    await db.signalements.update_many({"annonce_id": annonce["_id"]}, {"$set": {"traite": True}})
    await db.decisions_moderation.insert_one({
        "annonce_id": annonce["_id"],
        "moderateur_id": moderateur["_id"],
        "decision": data.decision,
        "bannir_vendeur": data.bannir_vendeur,
        "justification": data.justification,
        "score_au_moment": (annonce.get("score") or {}).get("global", 0),
        "cree_le": maintenant(),
    })
    return {"message": "Décision enregistrée", "annonces_bloquees_du_vendeur": nb_bloquees,
            "annonces_reevaluees_du_reseau": nb_rescorees}


@router.get("/vendeurs/{vendeur_id}/reseau")
async def reseau(vendeur_id: str, _: dict = Depends(exiger_role("moderateur"))):
    """Comptes reliés au vendeur (téléphone ou description partagés), calculés par Neo4j."""
    return await graph.reseau_vendeur(oid(vendeur_id))


@router.websocket("/ws")
async def flux_temps_reel(websocket: WebSocket, token: str = Query(...)):
    """Pousse en direct les annonces qui entrent dans la file (change stream MongoDB).

    Nécessite un replica set (Atlas, ou mongod lancé avec --replSet).
    """
    try:
        user = await utilisateur_depuis_token(token)
    except HTTPException:
        await websocket.close(code=4401)
        return
    if user["role"] != "moderateur":
        await websocket.close(code=4403)
        return
    await websocket.accept()

    pipeline = [
        {"$match": {
            "operationType": {"$in": ["insert", "update", "replace"]},
            "fullDocument.statut": {"$in": STATUTS_FILE},
        }},
        {"$project": {"operationType": 1, "fullDocument._id": 1, "fullDocument.titre": 1,
                      "fullDocument.statut": 1, "fullDocument.score": 1,
                      "fullDocument.nb_signalements": 1, "fullDocument.type": 1,
                      "fullDocument.ville": 1, "fullDocument.prix": 1, "fullDocument.vendeur": 1}},
    ]

    async def ecouter_client():
        # Détecte la déconnexion du navigateur
        while True:
            await websocket.receive_text()

    tache_client = asyncio.create_task(ecouter_client())
    try:
        async with get_db().annonces.watch(pipeline, full_document="updateLookup") as flux:
            await websocket.send_json({"type": "connecte"})
            while not tache_client.done():
                change = await flux.try_next()
                if change is None:
                    await asyncio.sleep(0.5)
                    continue
                await websocket.send_json({
                    "type": "annonce",
                    "operation": change["operationType"],
                    "annonce": serialiser(change["fullDocument"]),
                })
    except OperationFailure as e:
        log.warning("Change streams indisponibles : %s", e)
        await websocket.send_json({
            "type": "erreur",
            "message": "Temps réel indisponible : MongoDB doit être un replica set (Atlas ou --replSet). "
                       "La file se rafraîchit toutes les 20 secondes à la place.",
        })
        await websocket.close()
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        tache_client.cancel()
