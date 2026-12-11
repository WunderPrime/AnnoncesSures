from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    # Local (Docker / mongod) : mongodb://localhost:27017/?directConnection=true
    # Atlas : mongodb+srv://user:mdp@cluster.xxxxx.mongodb.net/
    mongodb_uri: str = "mongodb://localhost:27017/?directConnection=true"
    mongodb_db: str = "fausses_annonces"

    jwt_secret: str = "change-moi-en-production"
    jwt_expire_minutes: int = 60 * 24

    cors_origins: str = "http://localhost:5173"

    # Seconde base NoSQL : Neo4j (graphe des liens entre comptes). Facultative.
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "motdepasse123"
    neo4j_database: str = "neo4j"

    # Modèle texte (créé par ml/train_text_model.py). Optionnel : sans lui,
    # le score texte n'utilise que les règles.
    model_path: str = str(BACKEND_DIR / "models" / "text_model.joblib")

    # Pondérations et seuils du score
    poids_prix: float = 0.35
    poids_texte: float = 0.35
    poids_vendeur: float = 0.30
    seuil_publication: int = 70
    seuil_blocage: int = 40
    signalements_blocage: int = 5

    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")


settings = Settings()
