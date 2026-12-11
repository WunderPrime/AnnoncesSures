from motor.motor_asyncio import AsyncIOMotorClient

from app.config import settings

_client: AsyncIOMotorClient | None = None


def get_client() -> AsyncIOMotorClient:
    global _client
    if _client is None:
        # tz_aware=True : les dates lues sont des datetime avec fuseau (UTC),
        # sinon les comparaisons avec datetime.now(timezone.utc) plantent.
        _client = AsyncIOMotorClient(settings.mongodb_uri, tz_aware=True, serverSelectionTimeoutMS=8000)
    return _client


def get_db():
    return get_client()[settings.mongodb_db]


def close_client():
    global _client
    if _client is not None:
        _client.close()
        _client = None
