"""Démarrage de l'API dans Docker.

1. attend que MongoDB réponde ;
2. si la base est vide (premier lancement) : génère les données et le graphe Neo4j,
   puis entraîne le modèle d'IA ; si seul le modèle manque : l'entraîne ;
3. lance l'API (uvicorn) sur le port 8000.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

from pymongo import MongoClient

from app.config import settings


def attendre_mongo() -> MongoClient:
    for essai in range(60):
        try:
            client = MongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=2000)
            client.admin.command("ping")
            return client
        except Exception:
            print(f"En attente de MongoDB ({essai + 1}/60)...", flush=True)
            time.sleep(2)
    sys.exit("MongoDB ne répond pas : vérifiez « docker compose ps ».")


def lancer(*module: str) -> None:
    print(">", "python -m", " ".join(module), flush=True)
    subprocess.run([sys.executable, "-m", *module], check=True)


def main() -> None:
    client = attendre_mongo()
    nb = client[settings.mongodb_db]["annonces"].count_documents({})
    client.close()
    if nb == 0:
        print("Premier lancement : génération des données (1 à 2 minutes)...", flush=True)
        lancer("scripts.generate_data")
        lancer("ml.train_text_model")
    elif not Path(settings.model_path).exists():
        lancer("ml.train_text_model")
    else:
        print(f"Base déjà remplie ({nb} annonces) : démarrage direct.", flush=True)
    os.execvp(sys.executable, [sys.executable, "-m", "uvicorn", "app.main:app",
                               "--host", "0.0.0.0", "--port", "8000"])


if __name__ == "__main__":
    main()
