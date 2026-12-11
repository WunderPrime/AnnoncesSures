import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pymongo.errors import WriteError
from fastapi.middleware.cors import CORSMiddleware

from app import graph
from app.config import settings
from app.db import close_client, get_client, get_db
from app.routers import annonces, auth, moderation, signalements, stats
from app.services.scoring import charger_modele
from app.utils import maintenant

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(name)s  %(message)s")


async def expirer_annonces_periodiquement():
    """Passe en 'expiree' les annonces dont expire_le est dépassée (toutes les heures)."""
    while True:
        try:
            res = await get_db().annonces.update_many(
                {"expire_le": {"$lt": maintenant()}, "statut": {"$in": ["publiee", "a_verifier"]}},
                {"$set": {"statut": "expiree"}})
            if res.modified_count:
                logging.info("%d annonce(s) expirée(s)", res.modified_count)
        except Exception as e:
            logging.warning("Expiration des annonces : %s", e)
        await asyncio.sleep(3600)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await get_client().admin.command("ping")
    logging.info("Connecté à MongoDB (%s)", settings.mongodb_db)
    if charger_modele() is None:
        logging.info("Pas de modèle texte : score texte calculé par règles uniquement")
    await graph.connecter()
    tache = asyncio.create_task(expirer_annonces_periodiquement())
    yield
    tache.cancel()
    await graph.fermer()
    close_client()


app = FastAPI(
    title="Détection de fausses annonces",
    description="Plateforme d'annonces avec score de fiabilité (texte, prix, vendeur) et modération.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.exception_handler(WriteError)
async def erreur_validation_mongo(request: Request, exc: WriteError):
    """Un document refusé par le validateur $jsonSchema renvoie une 400 lisible au lieu d'une 500."""
    logging.warning("Document refusé par MongoDB : %s", exc.details)
    return JSONResponse(status_code=400, content={"detail": "Données refusées par la validation MongoDB",
                                                  "mongo": (exc.details or {}).get("errInfo")})


app.include_router(auth.router)
app.include_router(annonces.router)
app.include_router(signalements.router)
app.include_router(moderation.router)
app.include_router(stats.router)


@app.get("/health", tags=["Système"])
async def health():
    await get_client().admin.command("ping")
    db = get_db()
    return {
        "status": "ok",
        "base": db.name,
        "collections": sorted(await db.list_collection_names()),
        "modele_texte": charger_modele() is not None,
        "neo4j": graph.disponible,
    }
