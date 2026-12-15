"""Сервис отчётов.

Своей базы нет. Анкету и ответы он получает у основного сервиса по HTTP
и считает, сколько раз выбран каждый вариант в вопросах single_choice.
"""

from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """MAIN_API_URL в Compose указывает на контейнер api, не на localhost."""

    model_config = SettingsConfigDict(extra="ignore")

    main_api_url: str = "http://localhost:8000"


settings = Settings()
client: httpx.AsyncClient | None = None


class OptionCount(BaseModel):
    """Один вариант и число его выборов."""

    value: str = Field(description="Вариант ответа")
    count: int = Field(description="Сколько раз его выбрали")


class ChoiceQuestionReport(BaseModel):
    """Вопрос с выбором варианта и раскладка по ответам."""

    question_id: str
    text: str
    options: list[OptionCount]


class SurveyReport(BaseModel):
    """Отчёт по одной анкете. Текстовые вопросы сюда не попадают."""

    survey_id: str
    title: str
    response_count: int
    questions: list[ChoiceQuestionReport] = Field(
        description="Только вопросы с выбором одного варианта"
    )


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Один HTTP-клиент на процесс: так не открывается новое соединение на каждый отчёт."""
    global client
    client = httpx.AsyncClient(base_url=settings.main_api_url, timeout=10)
    yield
    await client.aclose()
    client = None


app = FastAPI(
    title="Сервис отчётов",
    description=(
        "Считает, сколько раз выбран каждый вариант в вопросах с одиночным выбором. "
        "Своей базы нет: анкету и ответы запрашивает у основного сервиса по HTTP."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_client() -> httpx.AsyncClient:
    if client is None:
        raise RuntimeError("HTTP-клиент не инициализирован")
    return client


async def load_json(path: str) -> object:
    """Читает JSON основного сервиса и переводит его сбои в ответы этого сервиса."""
    try:
        response = await get_client().get(path)
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="Основной сервис недоступен")
    if response.status_code == 404:
        raise HTTPException(status_code=404, detail="Анкета не найдена")
    if response.status_code == 400:
        raise HTTPException(status_code=400, detail="Некорректный идентификатор анкеты")
    if response.status_code >= 400:
        raise HTTPException(status_code=502, detail="Основной сервис вернул ошибку")
    return response.json()


def build_report(survey: dict, responses: list[dict]) -> SurveyReport:
    """Считает выборы. Неизвестный или пустой вариант в счётчики не попадает."""
    questions: list[ChoiceQuestionReport] = []
    for question in survey.get("questions", []):
        if question.get("type") != "single_choice":
            continue
        counts = {option: 0 for option in question.get("options", [])}
        for response in responses:
            for answer in response.get("answers", []):
                if answer.get("question_id") != question.get("id"):
                    continue
                value = answer.get("value")
                if value in counts:
                    counts[value] += 1
        questions.append(
            ChoiceQuestionReport(
                question_id=question["id"],
                text=question["text"],
                options=[OptionCount(value=option, count=count) for option, count in counts.items()],
            )
        )
    return SurveyReport(
        survey_id=survey["id"],
        title=survey["title"],
        response_count=len(responses),
        questions=questions,
    )


@app.get(
    "/reports/{survey_id}",
    response_model=SurveyReport,
    summary="Отчёт по вариантам ответов",
    responses={
        404: {"description": "Анкета не найдена"},
        502: {"description": "Основной сервис недоступен или вернул ошибку"},
    },
)
async def survey_report(survey_id: str) -> SurveyReport:
    """Два запроса к основному сервису: сама анкета и все её ответы."""
    survey = await load_json(f"/surveys/{survey_id}")
    responses = await load_json(f"/surveys/{survey_id}/responses")
    if not isinstance(survey, dict) or not isinstance(responses, list):
        raise HTTPException(status_code=502, detail="Основной сервис вернул неожиданный ответ")
    return build_report(survey, responses)


@app.get("/health", tags=["Служебное"], summary="Проверка сервиса отчётов")
async def health() -> dict:
    """Живость процесса. Доступность основного сервиса здесь не проверяется."""
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
async def root() -> RedirectResponse:
    return RedirectResponse("/docs")
