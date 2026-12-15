"""Точка входа основного сервиса.

Сервис принимает анкеты и ответы, хранит их в MongoDB и отдаёт документацию
OpenAPI на /docs. Подсчётом вариантов занимается отдельный сервис отчётов.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse

from app.database import connect, disconnect
from app.routers import responses, surveys
from app.utils import format_validation_error


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Открывает MongoDB при старте процесса и закрывает соединение при остановке."""
    await connect()
    yield
    await disconnect()


app = FastAPI(
    title="Сервис анкет",
    description=(
        "Основной сервис хранит анкеты и ответы в MongoDB. "
        "Состав вопросов можно менять только до первого заполнения. "
        "Сервис отчётов забирает эти данные по HTTP и считает варианты ответов."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# Браузерный клиент может быть открыт с другого адреса, поэтому запросы к API разрешены.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(surveys.router)
app.include_router(responses.router)


@app.exception_handler(RequestValidationError)
async def validation_handler(_: object, exc: RequestValidationError) -> JSONResponse:
    """Заменяет стандартный ответ Pydantic списком ошибок на русском языке."""
    return JSONResponse(
        status_code=422,
        content={
            "detail": "Проверьте введённые данные",
            "errors": [format_validation_error(error) for error in exc.errors()],
        },
    )


@app.get("/health", tags=["Служебное"], summary="Проверка сервиса и базы")
async def health() -> dict:
    """Команда ping проверяет, что соединение с MongoDB живое."""
    from app.database import get_db

    await get_db().command("ping")
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
async def root() -> RedirectResponse:
    """Корень сервиса сразу открывает Swagger UI."""
    return RedirectResponse("/docs")
