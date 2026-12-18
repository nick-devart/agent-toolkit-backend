"""
Pydantic schemas for request / response validation.
"""

from pydantic import BaseModel, Field, field_validator
from typing import Any, Optional, Literal


# Top-level tool request envelope

class ToolRequest(BaseModel):
    caller_id: str = Field(..., min_length=1, description="ID of the caller (student, parent, or coach)")
    role: Literal["teen", "parent", "coach"] = Field(..., description="Role of the caller")
    args: dict[str, Any] = Field(default_factory=dict, description="Tool-specific arguments")

    @field_validator("caller_id")
    @classmethod
    def caller_id_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("caller_id must not be blank")
        return v.strip()


# Tool-specific argument schemas (validated inside tool handlers)

class ListStudentsArgs(BaseModel):
    name: Optional[str] = Field(None, description="Optional partial name filter (case-insensitive)")


class GetRoadmapArgs(BaseModel):
    student_id: str = Field(..., min_length=1, description="ID of the student whose roadmap to retrieve")


class ListSessionsArgs(BaseModel):
    student_id: str = Field(..., min_length=1, description="ID of the student")
    status: Optional[Literal["upcoming", "past"]] = Field(
        None,
        description="Filter sessions by temporal status: 'upcoming' or 'past'"
    )


class GetProgressArgs(BaseModel):
    student_id: str = Field(..., min_length=1, description="ID of the student")
    from_date: Optional[str] = Field(None, alias="from", description="Start date (YYYY-MM-DD), inclusive")
    to_date: Optional[str] = Field(None, alias="to", description="End date (YYYY-MM-DD), inclusive")

    model_config = {"populate_by_name": True}


class SearchFaqsArgs(BaseModel):
    query: str = Field(..., min_length=1, max_length=500, description="Search query string")

    @field_validator("query")
    @classmethod
    def query_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("query must not be blank")
        return v.strip()


class RescheduleSessionArgs(BaseModel):
    session_id: str = Field(..., min_length=1, description="ID of the session to reschedule")
    new_datetime: str = Field(..., min_length=1, description="New ISO 8601 datetime for the session")


class EscalateToCoachArgs(BaseModel):
    student_id: str = Field(..., min_length=1, description="ID of the student")
    reason: str = Field(..., min_length=1, max_length=200, description="Short reason for escalation")
    summary: str = Field(..., min_length=1, max_length=2000, description="Detailed summary")

    @field_validator("reason", "summary")
    @classmethod
    def not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Field must not be blank")
        return v.strip()


class LogFeedbackArgs(BaseModel):
    student_id: str = Field(..., min_length=1, description="ID of the student")
    text: str = Field(..., min_length=1, max_length=5000, description="Feedback text")

    @field_validator("text")
    @classmethod
    def text_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Feedback text must not be blank")
        return v.strip()
