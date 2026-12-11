from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from app import graph
from app.db import get_db
from app.schemas import AnnonceIn, AnnonceMaj
from app.security import exiger_role, utilisateur_courant, utilisateur_optionnel
from app.services.scoring import STATUTS_VISIBLES, calculer_score
from app.utils import PROJECTION_PUBLIQUE, maintenant, oid, serialiser

router = APIRouter(prefix="/annonces", tags=["Annonces"])

DUREE_VALIDITE = timedelta(days=30)


@router.get("")
async def lister(
    type: Literal["vente", "location", "emploi"] | None = None,
    ville: str | None = None,
    prix_min: float | None = Query(None, ge=0),
    prix_max: float | None = Query(None, ge=0),
    q: str | None = Query(None, description="Recherche plein texte (titre + description)"),
    tri: Literal["recent", "prix_asc", "prix_desc", "fiabilite"] = "recent",
    page: int = Query(1, ge=1),
    limite: int = Query(20, ge=1, le=100),
):
    """Annonces visibles par le public (publiées ou à vérifier)."""
    filtre: dict = {"statut": {"$in": STATUTS_VISIBLES}}
    if type:
        filtre["type"] = type
    if ville:
        filtre["ville"] = ville
    if prix_min is not None or prix_max is not None:
        filtre["prix"] = {}
        if prix_min is not None:
            filtre["prix"]["$gte"] = prix_min
        if prix_max is not None:
            filtre["prix"]["$lte"] = prix_max

    projection = dict(PROJECTION_PUBLIQUE)
    if q:
        filtre["$text"] = {"$search": q}
        projection = {"pertinence": {"$meta": "textScore"}, **{k: 0 for k in PROJECTION_PUBLIQUE}}
        # Mélanger inclusion ($meta) et exclusion est autorisé pour $meta
        tri_mongo = [("pertinence", {"$meta": "textScore"})]
    else:
        tri_mongo = {
            "recent": [("cree_le", -1)],
            "prix_asc": [("prix", 1)],
            "prix_desc": [("prix", -1)],
            "fiabilite": [("score.global", -1)],
        }[tri]

    db = get_db()
    total = await db.annonces.count_documents(filtre)
    curseur = db.annonces.find(filtre, projection).sort(tri_mongo).skip((page - 1) * limite).limit(limite)
    return {"total": total, "page": page, "limite": limite, "annonces": serialiser(await curseur.to_list(limite))}


@router.get("/villes")
async def villes():
    return sorted(v for v in await get_db().annonces.distinct("ville") if v)


@router.get("/mes-annonces")
async def mes_annonces(user: dict = Depends(exiger_role("vendeur"))):
    docs = await get_db().annonces.find(
        {"vendeur._id": user["_id"]}, PROJECTION_PUBLIQUE).sort("cree_le", -1).to_list(500)
    return serialiser(docs)


@router.get("/{annonce_id}")
async def detail(annonce_id: str, user: dict | None = Depends(utilisateur_optionnel)):
    annonce = await get_db().annonces.find_one({"_id": oid(annonce_id)}, PROJECTION_PUBLIQUE)
    if not annonce:
        raise HTTPException(status_code=404, detail="Annonce introuvable")
    est_proprio = user is not None and annonce["vendeur"]["_id"] == user["_id"]
    est_modo = user is not None and user["role"] == "moderateur"
    if annonce["statut"] not in STATUTS_VISIBLES and not (est_proprio or est_modo):
        raise HTTPException(status_code=404, detail="Annonce introuvable")
    return serialiser(annonce)


@router.post("", status_code=201)
async def creer(data: AnnonceIn, user: dict = Depends(exiger_role("vendeur"))):
    if user.get("profil_confiance", {}).get("banni"):
        raise HTTPException(status_code=403, detail="Compte banni")
    db = get_db()
    now = maintenant()
    annonce = {
        **data.model_dump(),
        "devise": "MAD",
        "vendeur": {"_id": user["_id"], "nom": user["nom"]},
        "statut": "a_verifier",
        "nb_signalements": 0,
        "cree_le": now,
        "modifie_le": now,
        "expire_le": now + DUREE_VALIDITE,
    }
    if not annonce["contact"].get("telephone") and user.get("telephone"):
        annonce["contact"]["telephone"] = user["telephone"]

    annonce.update(await calculer_score(db, annonce, user))
    res = await db.annonces.insert_one(annonce)
    await db.utilisateurs.update_one({"_id": user["_id"]}, {"$inc": {"profil_confiance.nb_annonces_publiees": 1}})
    annonce["_id"] = res.inserted_id
    await graph.sync_annonce(annonce, user)
    return serialiser({k: v for k, v in annonce.items() if k not in PROJECTION_PUBLIQUE})


@router.put("/{annonce_id}")
async def modifier(annonce_id: str, data: AnnonceMaj, user: dict = Depends(exiger_role("vendeur"))):
    db = get_db()
    annonce = await db.annonces.find_one({"_id": oid(annonce_id)})
    if not annonce or annonce["vendeur"]["_id"] != user["_id"]:
        raise HTTPException(status_code=404, detail="Annonce introuvable")
    if annonce["statut"] == "rejetee":
        raise HTTPException(status_code=400, detail="Une annonce rejetée ne peut plus être modifiée")

    changements = data.model_dump(exclude_none=True)
    if not changements:
        raise HTTPException(status_code=400, detail="Aucune modification")
    annonce.update(changements)
    annonce["modifie_le"] = maintenant()
    # Une modification annule la validation manuelle : on rescore normalement
    annonce["valide_manuellement"] = False

    maj = {**changements, "modifie_le": annonce["modifie_le"], "valide_manuellement": False}
    maj.update(await calculer_score(db, annonce, user))
    await db.annonces.update_one({"_id": annonce["_id"]}, {"$set": maj})
    annonce.update(maj)
    await graph.sync_annonce(annonce, user)
    return serialiser({k: v for k, v in annonce.items() if k not in PROJECTION_PUBLIQUE})


@router.delete("/{annonce_id}", status_code=204)
async def supprimer(annonce_id: str, user: dict = Depends(utilisateur_courant)):
    db = get_db()
    annonce = await db.annonces.find_one({"_id": oid(annonce_id)}, {"vendeur": 1})
    if not annonce:
        raise HTTPException(status_code=404, detail="Annonce introuvable")
    if annonce["vendeur"]["_id"] != user["_id"] and user["role"] != "moderateur":
        raise HTTPException(status_code=403, detail="Accès refusé")
    await db.annonces.delete_one({"_id": annonce["_id"]})
    await db.signalements.delete_many({"annonce_id": annonce["_id"]})
    await graph.supprimer_annonce(annonce["_id"])
