# Операции с анкетами: список, создание, просмотр, изменение и удаление.

import re
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Query, Response

from app.database import get_db
from app.schemas import SurveyOut, SurveyWrite
from app.utils import (
    build_questions,
    parse_object_id,
    questions_unchanged,
    survey_to_out,
)

router = APIRouter(prefix="/surveys", tags=["Анкеты"])


# Ищет подстроку без учёта регистра и может оставить только заполненные анкеты.
# re.escape не даёт символам вроде точки и скобки стать частью регулярного выражения.
@router.get("", response_model=list[SurveyOut], summary="Список анкет")
async def list_surveys(
    q: str | None = Query(default=None, description="Поиск по названию и описанию"),
    has_responses: bool | None = Query(
        default=None,
        description="true — только анкеты с ответами, false — только без ответов",
    ),
) -> list[dict]:
    query: dict = {}
    if q and q.strip():
        pattern = re.escape(q.strip())
        query["$or"] = [
            {"title": {"$regex": pattern, "$options": "i"}},
            {"description": {"$regex": pattern, "$options": "i"}},
        ]
    if has_responses is True:
        query["response_count"] = {"$gt": 0}
    elif has_responses is False:
        query["response_count"] = 0

    cursor = get_db().surveys.find(query).sort("created_at", -1)
    return [survey_to_out(document) async for document in cursor]


# Кладёт анкету в коллекцию surveys. Счётчик ответов сначала равен нулю.
@router.post("", response_model=SurveyOut, status_code=201, summary="Создать анкету")
async def create_survey(payload: SurveyWrite) -> dict:
    now = datetime.now(timezone.utc)
    document = {
        "title": payload.title,
        "description": payload.description,
        "questions": build_questions(payload.questions),
        "created_at": now,
        "updated_at": now,
        "response_count": 0,
    }
    result = await get_db().surveys.insert_one(document)
    document["_id"] = result.inserted_id
    return survey_to_out(document)


@router.get(
    "/{survey_id}",
    response_model=SurveyOut,
    summary="Открыть анкету",
    responses={404: {"description": "Анкета не найдена"}},
)
async def get_survey(survey_id: str) -> dict:
    document = await get_db().surveys.find_one({"_id": parse_object_id(survey_id)})
    if document is None:
        raise HTTPException(status_code=404, detail="Анкета не найдена")
    return survey_to_out(document)


# Название и описание меняются всегда.
# Список вопросов перезаписывается только до первого заполнения.
# Если ответы уже есть, пришедший список должен совпасть с сохранённым, иначе это 409.
# find_one может вернуть None, если анкету успели удалить между записью и чтением.
@router.put(
    "/{survey_id}",
    response_model=SurveyOut,
    summary="Изменить анкету",
    responses={
        404: {"description": "Анкета не найдена"},
        409: {"description": "Состав вопросов уже нельзя менять"},
    },
)
async def update_survey(survey_id: str, payload: SurveyWrite) -> dict:
    database = get_db()
    oid = parse_object_id(survey_id)
    document = await database.surveys.find_one({"_id": oid})
    if document is None:
        raise HTTPException(status_code=404, detail="Анкета не найдена")

    changes: dict = {
        "title": payload.title,
        "description": payload.description,
        "updated_at": datetime.now(timezone.utc),
    }
    if document.get("response_count", 0) > 0:
        if not questions_unchanged(document["questions"], payload.questions):
            raise HTTPException(
                status_code=409,
                detail="Состав вопросов нельзя менять после первого заполнения анкеты",
            )
    else:
        changes["questions"] = build_questions(payload.questions)

    await database.surveys.update_one({"_id": oid}, {"$set": changes})
    updated = await database.surveys.find_one({"_id": oid})
    if updated is None:
        raise HTTPException(status_code=404, detail="Анкета не найдена")
    return survey_to_out(updated)


# Удаляет анкету и все документы ответов, которые на неё ссылаются.
@router.delete(
    "/{survey_id}",
    status_code=204,
    summary="Удалить анкету",
    responses={404: {"description": "Анкета не найдена"}},
)
async def delete_survey(survey_id: str) -> Response:
    database = get_db()
    oid = parse_object_id(survey_id)
    document = await database.surveys.find_one({"_id": oid})
    if document is None:
        raise HTTPException(status_code=404, detail="Анкета не найдена")
    await database.responses.delete_many({"survey_id": survey_id})
    await database.surveys.delete_one({"_id": oid})
    return Response(status_code=204)
