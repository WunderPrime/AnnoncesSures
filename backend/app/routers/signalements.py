from fastapi import APIRouter, Depends, HTTPException
from pymongo.errors import DuplicateKeyError

from app import graph
from app.db import get_db
from app.schemas import SignalementIn
from app.security import exiger_role, utilisateur_courant
from app.services.scoring import STATUTS_VISIBLES, rescorer_annonce
from app.utils import maintenant, oid, serialiser

router = APIRouter(tags=["Signalements"])


@router.post("/annonces/{annonce_id}/signalements", status_code=201)
async def signaler(annonce_id: str, data: SignalementIn, user: dict = Depends(utilisateur_courant)):
    db = get_db()
    annonce = await db.annonces.find_one({"_id": oid(annonce_id)}, {"vendeur": 1, "statut": 1})
    if not annonce or annonce["statut"] not in STATUTS_VISIBLES:
        raise HTTPException(status_code=404, detail="Annonce introuvable")
    if annonce["vendeur"]["_id"] == user["_id"]:
        raise HTTPException(status_code=400, detail="Vous ne pouvez pas signaler votre propre annonce")

    doc = {
        "annonce_id": annonce["_id"],
        "auteur_id": user["_id"],
        "motif": data.motif,
        "traite": False,
        "cree_le": maintenant(),
    }
    if data.commentaire:
        doc["commentaire"] = data.commentaire
    try:
        await db.signalements.insert_one(doc)
    except DuplicateKeyError:  # index unique (annonce_id, auteur_id)
        raise HTTPException(status_code=409, detail="Vous avez déjà signalé cette annonce")

    # Compteur dénormalisé dans l'annonce + profil de confiance du vendeur
    await db.annonces.update_one({"_id": annonce["_id"]}, {"$inc": {"nb_signalements": 1}})
    await db.utilisateurs.update_one(
        {"_id": annonce["vendeur"]["_id"]}, {"$inc": {"profil_confiance.nb_signalements_recus": 1}})

    await graph.ajouter_signalement(user, annonce["_id"], data.motif)
    maj = await rescorer_annonce(db, annonce["_id"])
    await graph.maj_statut(annonce["_id"], maj["statut"])
    return {"message": "Signalement enregistré", "nb_signalements": maj["nb_signalements"], "statut": maj["statut"]}


@router.get("/signalements", tags=["Signalements"])
async def lister(annonce_id: str | None = None, traite: bool | None = None,
                 _: dict = Depends(exiger_role("moderateur"))):
    filtre = {}
    if annonce_id:
        filtre["annonce_id"] = oid(annonce_id)
    if traite is not None:
        filtre["traite"] = traite
    docs = await get_db().signalements.find(filtre).sort("cree_le", -1).to_list(500)
    return serialiser(docs)
