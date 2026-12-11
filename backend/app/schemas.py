from typing import Any, Literal

from pydantic import BaseModel, Field

TypeAnnonce = Literal["vente", "location", "emploi"]
Motif = Literal[
    "arnaque_paiement",
    "prix_irrealiste",
    "annonce_dupliquee",
    "fausses_photos",
    "contenu_inapproprie",
    "autre",
]


class InscriptionIn(BaseModel):
    nom: str = Field(min_length=2, max_length=80)
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    mot_de_passe: str = Field(min_length=6, max_length=72)
    telephone: str | None = None
    ville: str | None = None
    # Un modérateur ne peut pas s'inscrire lui-même (créé par le script de données)
    role: Literal["utilisateur", "vendeur"] = "utilisateur"


class ConnexionIn(BaseModel):
    email: str
    mot_de_passe: str


class ContactIn(BaseModel):
    telephone: str | None = None
    whatsapp_uniquement: bool = False


class AnnonceIn(BaseModel):
    type: TypeAnnonce
    titre: str = Field(min_length=5, max_length=150)
    description: str = Field(min_length=20, max_length=5000)
    prix: float = Field(ge=0)
    ville: str = Field(min_length=2)
    attributs: dict[str, Any] = {}
    images: list[str] = []
    contact: ContactIn = ContactIn()


class AnnonceMaj(BaseModel):
    titre: str | None = Field(default=None, min_length=5, max_length=150)
    description: str | None = Field(default=None, min_length=20, max_length=5000)
    prix: float | None = Field(default=None, ge=0)
    ville: str | None = None
    attributs: dict[str, Any] | None = None
    images: list[str] | None = None
    contact: ContactIn | None = None


class SignalementIn(BaseModel):
    motif: Motif
    commentaire: str | None = Field(default=None, max_length=500)


class DecisionIn(BaseModel):
    decision: Literal["valider", "rejeter"]
    justification: str = Field(min_length=3, max_length=500)
    bannir_vendeur: bool = False
