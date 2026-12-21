# Формы запросов и ответов основного сервиса.
# Модели проверяют JSON и попадают в OpenAPI, отдельные описания для Swagger не нужны.

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


# Два вида вопросов из предметной области.
class QuestionType(str, Enum):
    text = "text"
    single_choice = "single_choice"


# Вопрос, который присылает клиент. Идентификатор ему назначает сервер.
class QuestionIn(BaseModel):
    text: str = Field(min_length=1, max_length=500, description="Формулировка вопроса")
    type: QuestionType = Field(description="text — свободный текст, single_choice — один вариант из списка")
    options: list[str] | None = Field(
        default=None,
        description="Варианты ответа. Обязательны для single_choice и запрещены для text",
    )

    @field_validator("text")
    @classmethod
    def strip_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Текст вопроса не может быть пустым")
        return value

    # Свободный текст не имеет вариантов, выбор — не меньше двух разных.
    @model_validator(mode="after")
    def check_options(self) -> "QuestionIn":
        if self.type == QuestionType.single_choice:
            if not self.options or len(self.options) < 2:
                raise ValueError("Для вопроса с выбором нужно не меньше двух вариантов")
            if len(self.options) > 20:
                raise ValueError("У вопроса не может быть больше 20 вариантов")
            cleaned: list[str] = []
            for option in self.options:
                option = option.strip()
                if not option:
                    raise ValueError("Вариант ответа не может быть пустым")
                if len(option) > 200:
                    raise ValueError("Вариант ответа не может быть длиннее 200 символов")
                cleaned.append(option)
            if len(set(cleaned)) != len(cleaned):
                raise ValueError("Варианты ответа должны отличаться друг от друга")
            self.options = cleaned
        elif self.options is not None:
            raise ValueError("У вопроса со свободным текстом не должно быть вариантов ответа")
        return self


# Тело создания и изменения анкеты. Вопросы передаются целиком.
class SurveyWrite(BaseModel):
    title: str = Field(min_length=1, max_length=200, description="Название анкеты")
    description: str = Field(min_length=1, max_length=2000, description="Описание анкеты")
    questions: list[QuestionIn] = Field(min_length=1, max_length=50, description="Список вопросов")

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "title": "Оценка лекции",
                    "description": "Короткая анкета после занятия",
                    "questions": [
                        {"text": "Что запомнилось?", "type": "text"},
                        {
                            "text": "Как вы оцениваете занятие?",
                            "type": "single_choice",
                            "options": ["отлично", "хорошо", "удовлетворительно"],
                        },
                    ],
                }
            ]
        }
    )

    @field_validator("title", "description")
    @classmethod
    def strip_required(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Поле не может быть пустым")
        return value


# Вопрос, уже сохранённый в анкете: у него есть id.
class QuestionOut(BaseModel):
    id: str
    text: str
    type: QuestionType
    options: list[str] | None = None


# Анкета в ответах API. id — строковое представление ObjectId MongoDB.
class SurveyOut(BaseModel):
    id: str
    title: str
    description: str
    questions: list[QuestionOut]
    created_at: datetime
    updated_at: datetime
    response_count: int = Field(description="Сколько раз анкету уже заполнили")


# Один ответ внутри отправленного заполнения.
class AnswerIn(BaseModel):
    question_id: str = Field(min_length=1, description="Идентификатор вопроса из анкеты")
    value: str = Field(min_length=1, max_length=2000, description="Текст ответа или выбранный вариант")

    @field_validator("value")
    @classmethod
    def strip_value(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Ответ не может быть пустым")
        return value


# Заполнение анкеты. Клиент присылает ответ на каждый вопрос.
class ResponseCreate(BaseModel):
    answers: list[AnswerIn] = Field(min_length=1, description="Ответы на все вопросы анкеты")

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "answers": [
                        {"question_id": "идентификатор-вопроса-1", "value": "Понравились примеры"},
                        {"question_id": "идентификатор-вопроса-2", "value": "хорошо"},
                    ]
                }
            ]
        }
    )


class AnswerOut(BaseModel):
    question_id: str
    value: str


# Сохранённое заполнение: отдельный документ со ссылкой на анкету и датой.
class ResponseOut(BaseModel):
    id: str
    survey_id: str
    submitted_at: datetime
    answers: list[AnswerOut]
