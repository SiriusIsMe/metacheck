"""Схемы запросов и ответов REST API (источник для api/openapi.yaml)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ErrorBody(BaseModel):
    code: str = Field(examples=["not_found"])
    message: str
    request_id: str | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody


class DatasetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200, examples=["Каталог Zigzag, декабрь"])


class VersionOut(BaseModel):
    id: str
    number: int
    filename: str
    run_id: str
    status: str
    created_at: datetime


class DatasetOut(BaseModel):
    id: str
    name: str
    created_at: datetime
    versions: list[VersionOut]


class RunOut(BaseModel):
    id: str
    version_id: str
    dataset_id: str
    version_number: int
    status: str = Field(examples=["done"], description="pending | running | done | failed")
    summary: dict[str, Any] | None
    error_code: str | None
    error_message: str | None
    created_at: datetime
    finished_at: datetime | None


class IssueOut(BaseModel):
    rule: str = Field(examples=["R05"])
    severity: str = Field(examples=["error"])
    sku: str
    row_number: int
    field: str
    message: str


class ReportOut(BaseModel):
    run: RunOut
    issues: list[IssueOut]


class DiffOut(BaseModel):
    version_id: str
    previous_version_id: str
    counts: dict[str, int]
    fixed: list[IssueOut]
    remaining: list[IssueOut]
    new: list[IssueOut]
