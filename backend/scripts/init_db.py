"""Crée les collections avec validation $jsonSchema et les index.

Usage (depuis le dossier backend/) :
    python -m scripts.init_db

Le script est idempotent : on peut le relancer sans risque.
"""
import asyncio

from pymongo import ASCENDING, DESCENDING, TEXT
from pymongo.errors import CollectionInvalid

from app.db import get_db

STATUTS = ["publiee", "a_verifier", "bloquee", "rejetee", "expiree"]

VALIDATEURS = {
    "utilisateurs": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["nom", "email", "mot_de_passe_hash", "role", "cree_le"],
            "properties": {
                "nom": {"bsonType": "string"},
                "email": {"bsonType": "string", "pattern": "^.+@.+$"},
                "mot_de_passe_hash": {"bsonType": "string"},
                "telephone": {"bsonType": "string"},
                "role": {"enum": ["utilisateur", "vendeur", "moderateur"]},
                "ville": {"bsonType": "string"},
                "profil_confiance": {"bsonType": "object"},
                "cree_le": {"bsonType": "date"},
            },
        }
    },
    "annonces": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["type", "titre", "description", "prix", "ville", "vendeur", "statut", "cree_le"],
            "properties": {
                "type": {"enum": ["vente", "location", "emploi"]},
                "titre": {"bsonType": "string", "minLength": 5, "maxLength": 150},
                "description": {"bsonType": "string", "minLength": 20},
                "prix": {"bsonType": ["int", "long", "double", "decimal"], "minimum": 0},
                "devise": {"bsonType": "string"},
                "ville": {"bsonType": "string"},
                "attributs": {"bsonType": "object"},
                "images": {"bsonType": "array", "items": {"bsonType": "string"}},
                "vendeur": {
                    "bsonType": "object",
                    "required": ["_id"],
                    "properties": {"_id": {"bsonType": "objectId"}, "nom": {"bsonType": "string"}},
                },
                "statut": {"enum": STATUTS},
                "score": {
                    "bsonType": "object",
                    "properties": {
                        "global": {"bsonType": ["int", "double"], "minimum": 0, "maximum": 100},
                        "texte": {"bsonType": ["int", "double"], "minimum": 0, "maximum": 100},
                        "prix": {"bsonType": ["int", "double"], "minimum": 0, "maximum": 100},
                        "vendeur": {"bsonType": ["int", "double"], "minimum": 0, "maximum": 100},
                        "raisons": {"bsonType": "array", "items": {"bsonType": "string"}},
                    },
                },
                "nb_signalements": {"bsonType": "int", "minimum": 0},
                "cree_le": {"bsonType": "date"},
                "expire_le": {"bsonType": "date"},
            },
        }
    },
    "signalements": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["annonce_id", "auteur_id", "motif", "traite", "cree_le"],
            "properties": {
                "annonce_id": {"bsonType": "objectId"},
                "auteur_id": {"bsonType": "objectId"},
                "motif": {
                    "enum": [
                        "arnaque_paiement",
                        "prix_irrealiste",
                        "annonce_dupliquee",
                        "fausses_photos",
                        "contenu_inapproprie",
                        "autre",
                    ]
                },
                "commentaire": {"bsonType": "string"},
                "traite": {"bsonType": "bool"},
                "cree_le": {"bsonType": "date"},
            },
        }
    },
    "decisions_moderation": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["annonce_id", "moderateur_id", "decision", "cree_le"],
            "properties": {
                "annonce_id": {"bsonType": "objectId"},
                "moderateur_id": {"bsonType": "objectId"},
                "decision": {"enum": ["valider", "rejeter"]},
                "bannir_vendeur": {"bsonType": "bool"},
                "justification": {"bsonType": "string"},
                "score_au_moment": {"bsonType": ["int", "double"]},
                "cree_le": {"bsonType": "date"},
            },
        }
    },
}


async def creer_collections(db):
    existantes = await db.list_collection_names()
    for nom, validateur in VALIDATEURS.items():
        if nom in existantes:
            # Met à jour le validateur si la collection existe déjà
            await db.command("collMod", nom, validator=validateur)
            print(f"[maj] validateur de '{nom}'")
        else:
            try:
                await db.create_collection(nom, validator=validateur)
                print(f"[ok] collection '{nom}' créée")
            except CollectionInvalid:
                pass


async def creer_index(db):
    a = db.annonces
    await a.create_index([("type", ASCENDING), ("ville", ASCENDING), ("prix", ASCENDING)])
    await a.create_index([("statut", ASCENDING), ("score.global", ASCENDING)])
    await a.create_index([("titre", TEXT), ("description", TEXT)], default_language="french")
    await a.create_index([("vendeur._id", ASCENDING)])
    await a.create_index([("expire_le", ASCENDING)])
    # Index utilisés par le moteur de scoring
    await a.create_index([("segment", ASCENDING), ("ville", ASCENDING), ("statut", ASCENDING)])
    await a.create_index([("description_hash", ASCENDING)])
    await a.create_index([("contact.telephone", ASCENDING)])

    u = db.utilisateurs
    await u.create_index([("email", ASCENDING)], unique=True)
    await u.create_index([("telephone", ASCENDING)])

    await db.signalements.create_index(
        [("annonce_id", ASCENDING), ("auteur_id", ASCENDING)], unique=True
    )
    await db.decisions_moderation.create_index(
        [("annonce_id", ASCENDING), ("cree_le", DESCENDING)]
    )
    print("[ok] index créés")


async def main():
    db = get_db()
    await db.client.admin.command("ping")
    print(f"Connecté à MongoDB, base '{db.name}'")
    await creer_collections(db)
    await creer_index(db)


if __name__ == "__main__":
    asyncio.run(main())
