from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


Severity = Literal["low", "medium", "high", "critical"]
FlightStatus = Literal["planned", "in_progress", "completed", "aborted"]
TaskStatus = Literal["open", "in_progress", "done", "rejected"]


class FlightCreate(BaseModel):
    """Данные для регистрации полёта."""

    model_config = ConfigDict(extra="forbid")

    field_id: int = Field(gt=0)
    drone_id: int = Field(gt=0)
    pilot_name: str = Field(min_length=2, max_length=150)
    started_at: datetime
    ended_at: datetime | None = None
    flight_status: FlightStatus = "planned"
    telemetry: dict[str, Any] = Field(default_factory=dict)

    @field_validator("pilot_name")
    @classmethod
    def clean_pilot_name(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Имя оператора должно содержать минимум 2 символа")
        return value

    @field_validator("started_at", "ended_at")
    @classmethod
    def require_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("Дата и время должны содержать часовой пояс, например Z или +03:00")
        return value

    @model_validator(mode="after")
    def validate_flight_period(self):
        if self.ended_at is not None and self.ended_at <= self.started_at:
            raise ValueError("Время окончания должно быть позже времени начала")
        if self.flight_status == "completed" and self.ended_at is None:
            raise ValueError("Для завершённого полёта необходимо указать ended_at")
        return self


class ObservationIn(BaseModel):
    """Данные одного обнаруженного наблюдения."""

    model_config = ConfigDict(extra="forbid")

    flight_id: int = Field(gt=0)
    issue_type: str = Field(min_length=2, max_length=80)
    severity: Severity
    confidence: float = Field(ge=0, le=1, allow_inf_nan=False)
    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)
    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)
    description: str = Field(min_length=3, max_length=1000)
    image_uri: str | None = Field(default=None, max_length=1000)
    source_payload: dict[str, Any] = Field(default_factory=dict)

    @field_validator("issue_type", "description")
    @classmethod
    def clean_required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Поле не может быть пустым")
        return value

    @field_validator("image_uri")
    @classmethod
    def clean_image_uri(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class TaskUpdate(BaseModel):
    """Разрешённые поля для частичного обновления задания."""

    model_config = ConfigDict(extra="forbid")

    status: TaskStatus | None = None
    agronomist_id: int | None = Field(default=None, gt=0)
    resolution_note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def validate_patch(self):
        if not self.model_fields_set:
            raise ValueError("Необходимо указать хотя бы одно поле для изменения")
        if "status" in self.model_fields_set and self.status is None:
            raise ValueError("Статус задания не может быть null")
        if self.resolution_note is not None:
            self.resolution_note = self.resolution_note.strip()
            if not self.resolution_note:
                raise ValueError("Комментарий не может быть пустым")
        return self
