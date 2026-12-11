from fastapi import APIRouter, Depends, HTTPException
from pymongo.errors import DuplicateKeyError

from app.db import get_db
from app.schemas import ConnexionIn, InscriptionIn
from app.security import creer_token, hacher_mot_de_passe, utilisateur_courant, verifier_mot_de_passe
from app.utils import maintenant, serialiser

router = APIRouter(prefix="/auth", tags=["Authentification"])


def utilisateur_public(u: dict) -> dict:
    u = {k: v for k, v in u.items() if k != "mot_de_passe_hash"}
    return serialiser(u)


@router.post("/inscription", status_code=201)
async def inscription(data: InscriptionIn):
    db = get_db()
    now = maintenant()
    doc = {
        "nom": data.nom,
        "email": data.email.lower(),
        "mot_de_passe_hash": hacher_mot_de_passe(data.mot_de_passe),
        "role": data.role,
        "profil_confiance": {
            "email_verifie": False,
            "telephone_verifie": False,
            "date_inscription": now,
            "nb_annonces_publiees": 0,
            "nb_annonces_rejetees": 0,
            "nb_signalements_recus": 0,
            "banni": False,
        },
        "cree_le": now,
    }
    # On n'enregistre pas les champs vides (le validateur $jsonSchema refuse null)
    if data.telephone:
        doc["telephone"] = data.telephone
    if data.ville:
        doc["ville"] = data.ville
    try:
        res = await db.utilisateurs.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(status_code=409, detail="Cet email est déjà utilisé")
    doc["_id"] = res.inserted_id
    return {"token": creer_token(str(res.inserted_id), data.role), "utilisateur": utilisateur_public(doc)}


@router.post("/connexion")
async def connexion(data: ConnexionIn):
    user = await get_db().utilisateurs.find_one({"email": data.email.lower()})
    if not user or not verifier_mot_de_passe(data.mot_de_passe, user["mot_de_passe_hash"]):
        raise HTTPException(status_code=401, detail="Email ou mot de passe incorrect")
    return {"token": creer_token(str(user["_id"]), user["role"]), "utilisateur": utilisateur_public(user)}


@router.get("/moi")
async def moi(user: dict = Depends(utilisateur_courant)):
    return utilisateur_public(user)
