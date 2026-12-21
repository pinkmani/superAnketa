# Общие операции основного сервиса: идентификаторы, ошибки и вид документов.

from uuid import uuid4

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import HTTPException

from app.schemas import QuestionIn, QuestionType

# Имена полей из JSON заменяются русскими словами в тексте ошибки 422.
FIELD_NAMES = {
    "title": "название",
    "description": "описание",
    "questions": "вопросы",
    "text": "текст",
    "type": "тип",
    "options": "варианты",
    "answers": "ответы",
    "question_id": "вопрос",
    "value": "ответ",
}


# Переводит id из адреса в ObjectId. Кривая строка — это 400, а не 500.
def parse_object_id(value: str, label: str = "анкеты") -> ObjectId:
    try:
        return ObjectId(value)
    except (InvalidId, TypeError):
        raise HTTPException(status_code=400, detail=f"Некорректный идентификатор {label}")


# Короткие английские сообщения Pydantic заменяются понятной формулировкой.
def translate_validation_message(message: str) -> str:
    prefix = "Value error, "
    if message.startswith(prefix):
        return message[len(prefix):]
    if message in {"Field required", "Missing required field"}:
        return "обязательное поле"
    if message.startswith("String should have at least") or message.startswith("List should have at least"):
        return "значение не может быть пустым"
    if message.startswith("String should have at most") or message.startswith("List should have at most"):
        return "значение слишком длинное"
    if "single_choice" in message and "text" in message:
        return "тип должен быть text или single_choice"
    return message


# Собирает одну строку вида «вопросы → 0 → текст: ...».
def format_validation_error(error: dict) -> str:
    message = translate_validation_message(error.get("msg", "Некорректное значение"))
    path = [FIELD_NAMES.get(str(part), str(part)) for part in error.get("loc", []) if part not in {"body", "query"}]
    if not path:
        return message
    return f"{' → '.join(path)}: {message}"


# Готовит вопросы к записи. У каждого вопроса свой id, у текста нет поля options.
# id, text и type — строки, options — список строк.
def build_questions(questions: list[QuestionIn]) -> list[dict]:
    stored: list[dict] = []
    for question in questions:
        item: dict[str, str | list[str]] = {
            "id": str(uuid4()),
            "text": question.text,
            "type": question.type.value,
        }
        if question.type == QuestionType.single_choice:
            item["options"] = list(question.options or [])
        stored.append(item)
    return stored


# Сравнивает состав вопросов без учёта id: текст, тип, порядок и варианты.
def questions_unchanged(existing: list[dict], incoming: list[QuestionIn]) -> bool:
    if len(existing) != len(incoming):
        return False
    for old, new in zip(existing, incoming):
        old_options = tuple(old.get("options") or [])
        new_options = tuple(new.options or [])
        if (old.get("text"), old.get("type"), old_options) != (new.text, new.type.value, new_options):
            return False
    return True


# Прячет внутреннее поле _id и отдаёт наружу строковый id.
def survey_to_out(document: dict) -> dict:
    return {
        "id": str(document["_id"]),
        "title": document["title"],
        "description": document["description"],
        "questions": document["questions"],
        "created_at": document["created_at"],
        "updated_at": document["updated_at"],
        "response_count": document.get("response_count", 0),
    }


# То же преобразование для документа ответа.
def response_to_out(document: dict) -> dict:
    return {
        "id": str(document["_id"]),
        "survey_id": document["survey_id"],
        "submitted_at": document["submitted_at"],
        "answers": document["answers"],
    }
