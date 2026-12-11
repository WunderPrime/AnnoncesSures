from datetime import timedelta

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import settings
from app.db import get_db
from app.utils import maintenant, oid

_bearer = HTTPBearer(auto_error=False)


# bcrypt est utilisé directement (passlib n'est plus maintenu et casse avec bcrypt >= 4.1)
def hacher_mot_de_passe(mdp: str) -> str:
    return bcrypt.hashpw(mdp.encode("utf-8")[:72], bcrypt.gensalt()).decode()


def verifier_mot_de_passe(mdp: str, hache: str) -> bool:
    try:
        return bcrypt.checkpw(mdp.encode("utf-8")[:72], hache.encode())
    except ValueError:
        return False


def creer_token(user_id: str, role: str) -> str:
    payload = {
        "sub": user_id,
        "role": role,
        "exp": maintenant() + timedelta(minutes=settings.jwt_expire_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def decoder_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token invalide ou expiré")


async def utilisateur_depuis_token(token: str) -> dict:
    payload = decoder_token(token)
    user = await get_db().utilisateurs.find_one({"_id": oid(payload["sub"])})
    if not user:
        raise HTTPException(status_code=401, detail="Utilisateur introuvable")
    return user


async def utilisateur_courant(
    cred: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> dict:
    if cred is None:
        raise HTTPException(status_code=401, detail="Connexion requise")
    return await utilisateur_depuis_token(cred.credentials)


async def utilisateur_optionnel(
    cred: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> dict | None:
    if cred is None:
        return None
    try:
        return await utilisateur_depuis_token(cred.credentials)
    except HTTPException:
        return None


def exiger_role(*roles: str):
    async def dependance(user: dict = Depends(utilisateur_courant)) -> dict:
        if user["role"] not in roles:
            raise HTTPException(status_code=403, detail="Accès refusé pour ce rôle")
        return user

    return dependance
