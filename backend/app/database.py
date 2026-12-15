"""Подключение к MongoDB.

Motor — асинхронный клиент. Соединение одно на процесс: его открывает
lifespan в main.py и отдают обработчикам через get_db().
"""

import asyncio

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from app.config import settings

client: AsyncIOMotorClient | None = None
db: AsyncIOMotorDatabase | None = None


def get_db() -> AsyncIOMotorDatabase:
    if db is None:
        raise RuntimeError("База данных не инициализирована")
    return db


async def connect() -> None:
    """Ждёт готовности базы и создаёт индексы для списков анкет и ответов."""
    global client, db
    client = AsyncIOMotorClient(settings.mongo_url)
    # Контейнер базы может подняться позже приложения, поэтому ping повторяется.
    for attempt in range(30):
        try:
            await client.admin.command("ping")
            break
        except Exception:
            if attempt == 29:
                raise RuntimeError("Не удалось подключиться к MongoDB")
            await asyncio.sleep(1)
    db = client[settings.db_name]
    await db.surveys.create_index("created_at")
    await db.responses.create_index("survey_id")
    await db.responses.create_index("submitted_at")


async def disconnect() -> None:
    global client, db
    if client is not None:
        client.close()
    client = None
    db = None
