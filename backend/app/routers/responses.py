"""Сохранение и выдача ответов.

Каждое заполнение — отдельный документ коллекции responses со ссылкой на анкету.
"""

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException

from app.database import get_db
from app.schemas import QuestionType, ResponseCreate, ResponseOut
from app.utils import parse_object_id, response_to_out

router = APIRouter(prefix="/surveys/{survey_id}/responses", tags=["Ответы"])


def _normalize_answers(questions: list[dict], payload: ResponseCreate) -> list[dict]:
    """Проверяет, что закрыты все вопросы анкеты, и раскладывает ответы в её порядке.

    Для single_choice значение обязано быть одним из заранее заданных вариантов.
    Повтор одного question_id и неизвестный вопрос отклоняются.
    """
    if len(payload.answers) != len(questions):
        raise HTTPException(status_code=422, detail="Нужно ответить на все вопросы анкеты")

    by_id = {question["id"]: question for question in questions}
    seen: set[str] = set()
    values: dict[str, str] = {}
    for answer in payload.answers:
        if answer.question_id not in by_id:
            raise HTTPException(status_code=422, detail="В ответе указан вопрос, которого нет в анкете")
        if answer.question_id in seen:
            raise HTTPException(status_code=422, detail="На один вопрос нельзя ответить дважды")
        seen.add(answer.question_id)
        question = by_id[answer.question_id]
        if question["type"] == QuestionType.single_choice.value and answer.value not in question.get("options", []):
            raise HTTPException(
                status_code=422,
                detail=f"Вариант «{answer.value}» не входит в список допустимых ответов",
            )
        values[answer.question_id] = answer.value

    return [{"question_id": question["id"], "value": values[question["id"]]} for question in questions]


@router.get("", response_model=list[ResponseOut], summary="Ответы на анкету")
async def list_responses(survey_id: str) -> list[dict]:
    """Возвращает заполнения выбранной анкеты, сначала самые новые."""
    database = get_db()
    survey = await database.surveys.find_one({"_id": parse_object_id(survey_id)})
    if survey is None:
        raise HTTPException(status_code=404, detail="Анкета не найдена")
    cursor = database.responses.find({"survey_id": survey_id}).sort("submitted_at", -1)
    return [response_to_out(document) async for document in cursor]


@router.post(
    "",
    response_model=ResponseOut,
    status_code=201,
    summary="Отправить заполненную анкету",
    responses={
        404: {"description": "Анкета не найдена"},
        422: {"description": "Ответы не соответствуют вопросам"},
    },
)
async def create_response(survey_id: str, payload: ResponseCreate) -> dict:
    """Пишет документ ответа и увеличивает response_count у анкеты.

    После первого такого увеличения состав вопросов этой анкеты уже нельзя менять.
    """
    database = get_db()
    oid = parse_object_id(survey_id)
    survey = await database.surveys.find_one({"_id": oid})
    if survey is None:
        raise HTTPException(status_code=404, detail="Анкета не найдена")

    document = {
        "survey_id": survey_id,
        "submitted_at": datetime.now(timezone.utc),
        "answers": _normalize_answers(survey["questions"], payload),
    }
    result = await database.responses.insert_one(document)
    await database.surveys.update_one({"_id": oid}, {"$inc": {"response_count": 1}})
    document["_id"] = result.inserted_id
    return response_to_out(document)
