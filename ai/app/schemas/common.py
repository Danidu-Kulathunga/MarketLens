from typing import Generic, Literal, Optional, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class Meta(BaseModel):
    timestamp: str
    version: str
    requestId: Optional[str] = None


class SuccessEnvelope(BaseModel, Generic[T]):
    status: Literal["success"] = "success"
    data: T
    meta: Meta


class ErrorDetail(BaseModel):
    field: Optional[str] = None
    issue: str


class ErrorInfo(BaseModel):
    code: str
    message: str
    details: list[ErrorDetail] = []


class ErrorEnvelope(BaseModel):
    status: Literal["error"] = "error"
    error: ErrorInfo
    meta: Meta


class PaginationMeta(BaseModel):
    limit: int
    offset: int
    total: int
    has_more: bool