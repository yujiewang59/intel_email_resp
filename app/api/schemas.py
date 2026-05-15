from typing import Any, Literal

from pydantic import BaseModel, Field


class EmailReplyRequest(BaseModel):
    email_text: str = Field(..., min_length=1, description="Raw email text in Japanese")


class ParsedEmail(BaseModel):
    app_version: str = ""
    os_version: str = ""
    device_name: str = ""
    inquiry_type: str = ""
    environment: str = ""
    inquiry_content: str = ""


class RetrievalDoc(BaseModel):
    score: float
    content: str


class EmailReplyResponse(BaseModel):
    result: str


class EmailReplyAcceptRequest(BaseModel):
    inquiry_text: str = Field(..., min_length=1, description="用户本次咨询内容")
    reply_text: str = Field(..., min_length=1, description="本次生成的回复内容")


class SimpleStatusResponse(BaseModel):
    status: str


class HealthResponse(BaseModel):
    status: Literal["idle", "processing", "success", "failed"]
    result: str = ""
    message: str = ""
