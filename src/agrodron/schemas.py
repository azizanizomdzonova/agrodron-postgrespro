from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field

Severity = Literal["low", "medium", "high", "critical"]

class ObservationIn(BaseModel):
    flight_id: int = Field(gt=0)
    issue_type: str = Field(min_length=2, max_length=80)
    severity: Severity
    confidence: float = Field(ge=0, le=1)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    description: str = Field(min_length=3, max_length=1000)
    image_uri: str | None = None
    source_payload: dict = {}

class TaskUpdate(BaseModel):
    status: Literal["open", "in_progress", "done", "rejected"] | None = None
    agronomist_id: int | None = None
    resolution_note: str | None = None
