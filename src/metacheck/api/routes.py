"""Маршруты REST API. Обработчики только переводят HTTP <-> прикладной слой."""

from __future__ import annotations

import csv
import io
from dataclasses import asdict
from typing import Annotated, Any, Literal

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from metacheck.api import schemas
from metacheck.api.observability import Metrics, request_id_var
from metacheck.app.services import CheckService
from metacheck.config import Settings
from metacheck.domain.models import Issue
from metacheck.infra.db import ping

E401: dict[int | str, dict[str, Any]] = {
    401: {"model": schemas.ErrorResponse, "description": "Нет или неверный токен"}
}
E404: dict[int | str, dict[str, Any]] = {
    **E401,
    404: {"model": schemas.ErrorResponse, "description": "Не найдено или чужой объект"},
}


def error_response(status: int, code: str, message: str) -> JSONResponse:
    body = {"error": {"code": code, "message": message, "request_id": request_id_var.get()}}
    return JSONResponse(status_code=status, content=body)


# --- зависимости ---
def get_service(request: Request) -> CheckService:
    service: CheckService = request.app.state.service
    return service


def get_settings_dep(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


bearer_scheme = HTTPBearer(
    auto_error=False, description="API-токен из API_TOKENS (без слова Bearer)"
)


def current_owner(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)] = None,
) -> str:
    """Bearer-токен -> владелец. Токены задаются в API_TOKENS (NFR-003)."""
    token = credentials.credentials if credentials else ""
    tokens: dict[str, str] = request.app.state.tokens
    owner = tokens.get(token)
    if owner is None:
        raise HTTPException(status_code=401, detail="Нужен заголовок Authorization: Bearer")
    return owner


Owner = Annotated[str, Depends(current_owner)]
Service = Annotated[CheckService, Depends(get_service)]


def issue_out(i: Issue) -> schemas.IssueOut:
    return schemas.IssueOut(
        rule=i.rule,
        severity=i.severity.value,
        sku=i.sku,
        row_number=i.row_number,
        field=i.field,
        message=i.message,
    )


def issues_csv(issues: list[Issue]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["row_number", "sku", "field", "rule", "severity", "message"])
    for i in issues:
        writer.writerow([i.row_number, i.sku, i.field, i.rule, i.severity.value, i.message])
    return buffer.getvalue()


# --- служебные ---
ops = APIRouter(tags=["ops"])


@ops.get("/health", summary="Процесс жив")
def health(settings: Annotated[Settings, Depends(get_settings_dep)]) -> dict[str, str]:
    return {"status": "ok", "version": settings.app_version}


@ops.get("/ready", summary="Готов принимать запросы (БД доступна)")
def ready(request: Request) -> JSONResponse:
    if ping(request.app.state.engine):
        return JSONResponse({"status": "ready"})
    return error_response(503, "db_unavailable", "База данных недоступна")


@ops.get("/metrics", response_class=PlainTextResponse, summary="Метрики Prometheus")
def metrics(request: Request) -> str:
    m: Metrics = request.app.state.metrics
    return m.render()


# --- предметные сценарии ---
api = APIRouter(prefix="/api/v1")


@api.post(
    "/datasets",
    status_code=201,
    response_model=schemas.DatasetOut,
    tags=["datasets"],
    responses=E401,
    summary="Создать набор данных (каталог), в который загружаются версии",
)
def create_dataset(
    body: schemas.DatasetCreate, owner: Owner, service: Service
) -> schemas.DatasetOut:
    return schemas.DatasetOut(**asdict(service.create_dataset(owner, body.name)))


@api.get(
    "/datasets/{dataset_id}", response_model=schemas.DatasetOut, tags=["datasets"], responses=E404
)
def get_dataset(dataset_id: str, owner: Owner, service: Service) -> schemas.DatasetOut:
    return schemas.DatasetOut(**asdict(service.get_dataset(owner, dataset_id)))


@api.post(
    "/datasets/{dataset_id}/versions",
    status_code=202,
    response_model=schemas.VersionOut,
    tags=["datasets"],
    responses={
        **E404,
        413: {"model": schemas.ErrorResponse, "description": "Файл больше лимита"},
        422: {"model": schemas.ErrorResponse, "description": "Файл нельзя разобрать"},
    },
    summary="Загрузить CSV (новую версию) и запустить проверку",
)
async def upload_version(
    dataset_id: str,
    owner: Owner,
    service: Service,
    settings: Annotated[Settings, Depends(get_settings_dep)],
    background: BackgroundTasks,
    file: Annotated[UploadFile, File(description="CSV, UTF-8, разделитель ',' или ';'")],
) -> schemas.VersionOut:
    content = await file.read(settings.max_upload_bytes + 1)
    view = service.upload_version(owner, dataset_id, file.filename or "upload.csv", content)
    background.add_task(service.execute_run, view.run_id)
    return schemas.VersionOut(**asdict(view))


@api.get(
    "/runs/{run_id}",
    response_model=schemas.RunOut,
    tags=["runs"],
    responses=E404,
    summary="Статус проверки и сводка",
)
def get_run(run_id: str, owner: Owner, service: Service) -> schemas.RunOut:
    return schemas.RunOut(**asdict(service.get_run(owner, run_id)))


@api.get(
    "/runs/{run_id}/report",
    response_model=schemas.ReportOut,
    tags=["runs"],
    responses={
        **E404,
        409: {"model": schemas.ErrorResponse, "description": "Проверка ещё не завершена"},
        200: {"content": {"text/csv": {}}, "description": "JSON или CSV (format=csv)"},
    },
    summary="Отчёт с проблемами по строкам",
)
def get_report(
    run_id: str,
    owner: Owner,
    service: Service,
    format: Literal["json", "csv"] = Query("json"),
) -> schemas.ReportOut | Response:
    run, issues = service.get_report(owner, run_id)
    if format == "csv":
        return Response(
            content=issues_csv(issues),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="report-{run_id}.csv"'},
        )
    return schemas.ReportOut(
        run=schemas.RunOut(**asdict(run)), issues=[issue_out(i) for i in issues]
    )


@api.get(
    "/versions/{version_id}/diff",
    response_model=schemas.DiffOut,
    tags=["runs"],
    responses={
        **E404,
        409: {"model": schemas.ErrorResponse, "description": "Нет прошлой версии / не готово"},
    },
    summary="Сравнение с предыдущей версией: исправлено / осталось / новое",
)
def get_diff(version_id: str, owner: Owner, service: Service) -> schemas.DiffOut:
    d = service.get_diff(owner, version_id)
    return schemas.DiffOut(
        version_id=d.version_id,
        previous_version_id=d.previous_version_id,
        counts=d.counts,
        fixed=[issue_out(i) for i in d.fixed],
        remaining=[issue_out(i) for i in d.remaining],
        new=[issue_out(i) for i in d.new],
    )
