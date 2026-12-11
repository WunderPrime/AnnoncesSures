from datetime import datetime, timezone

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import HTTPException


def maintenant() -> datetime:
    return datetime.now(timezone.utc)


def oid(valeur: str) -> ObjectId:
    try:
        return ObjectId(valeur)
    except (InvalidId, TypeError):
        raise HTTPException(status_code=400, detail="Identifiant invalide")


def serialiser(doc):
    """Convertit récursivement ObjectId et datetime pour la réponse JSON."""
    if isinstance(doc, list):
        return [serialiser(x) for x in doc]
    if isinstance(doc, dict):
        return {k: serialiser(v) for k, v in doc.items()}
    if isinstance(doc, ObjectId):
        return str(doc)
    if isinstance(doc, datetime):
        return doc.isoformat()
    return doc


# Champs internes jamais renvoyés au public
PROJECTION_PUBLIQUE = {"est_fausse": 0, "description_hash": 0}
