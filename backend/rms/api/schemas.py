from typing import Literal

from pydantic import BaseModel, Field


class QuestionRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)


class InviteDraftRequest(BaseModel):
    candidate_name: str
    candidate_email: str
    panel_emails: list[str]
    interview_date: str = Field(description="YYYY-MM-DD")
    interview_time: str = Field(description="HH:MM, 24-hour, in the configured timezone")
    duration_minutes: int


class InviteDecisionRequest(BaseModel):
    approve: bool


class LLMKeyRequest(BaseModel):
    provider: Literal["openrouter", "groq"]
    api_key: str = Field(min_length=10, max_length=300, pattern=r"^[A-Za-z0-9_\-\.]+$")


class CloseCandidatureRequest(BaseModel):
    note: str = Field(default="", max_length=4000)


class FeedbackRequest(BaseModel):
    decision: Literal["PASS", "REJECT"]
    note: str = Field(min_length=1, max_length=4000)
