"""Сборка приложения: зависимости, middleware (request_id, логи, метрики), контракт ошибок.

Запуск: uvicorn metacheck.api.main:create_app --factory
"""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from metacheck.api.observability import Metrics, configure_logging, request_id_var
from metacheck.api.routes import api, error_response, ops
from metacheck.app.errors import AppError
from metacheck.app.services import CheckService
from metacheck.config import Settings, get_settings
from metacheck.infra.db import make_engine, make_session_factory, ping

log = logging.getLogger("metacheck.api")

HTTP_CODES = {401: "unauthorized", 404: "not_found", 405: "method_not_allowed"}


async def observe_request(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """request_id в заголовке/логах, access-лог и метрики по шаблону маршрута (NFR-005)."""
    rid = request.headers.get("X-Request-ID") or uuid.uuid4().hex
    token = request_id_var.set(rid)
    started = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        response.headers["X-Request-ID"] = rid
        return response
    finally:
        elapsed = time.perf_counter() - started
        route = getattr(request.scope.get("route"), "path", "unmatched")
        request.app.state.metrics.observe_request(route, status, elapsed)
        log.info(
            "request",
            extra={
                "method": request.method,
                "route": route,
                "status": status,
                "duration_ms": round(elapsed * 1000, 1),
            },
        )
        request_id_var.reset(token)


async def on_app_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, AppError)  # noqa: S101 — обработчик зарегистрирован только на AppError
    return error_response(exc.status_code, exc.code, exc.message)


async def on_validation_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)  # noqa: S101
    first = exc.errors()[0] if exc.errors() else {}
    where = ".".join(str(p) for p in first.get("loc", []))
    return error_response(422, "validation_error", f"{where}: {first.get('msg', 'invalid')}")


async def on_http_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)  # noqa: S101
    code = HTTP_CODES.get(exc.status_code, "http_error")
    return error_response(exc.status_code, code, str(exc.detail))


async def on_unexpected(_: Request, exc: Exception) -> JSONResponse:
    """Стек и детали — только в лог; клиенту — нейтральное сообщение."""
    log.error("unhandled error", exc_info=exc)
    return error_response(500, "internal_error", "Внутренняя ошибка сервиса")


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    engine = make_engine(cfg.database_url)
    metrics = Metrics()
    service = CheckService(
        make_session_factory(engine),
        max_upload_bytes=cfg.max_upload_bytes,
        max_rows=cfg.max_rows,
        on_run_finished=metrics.observe_run,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        configure_logging(cfg.log_level)
        if ping(engine):
            recovered = service.recover_interrupted()
            if recovered:
                log.warning("interrupted runs marked failed", extra={"count": recovered})
        log.info("service started", extra={"version": cfg.app_version})
        yield
        engine.dispose()

    app = FastAPI(
        title="MetaCheck API",
        version="1.0.0",
        description="Проверка SEO-мета-тегов (RU/EN) в CSV-выгрузке каталога.",
        lifespan=lifespan,
    )
    app.state.settings = cfg
    app.state.engine = engine
    app.state.metrics = metrics
    app.state.service = service
    app.state.tokens = cfg.token_owners()

    app.middleware("http")(observe_request)
    app.add_exception_handler(AppError, on_app_error)
    app.add_exception_handler(RequestValidationError, on_validation_error)
    app.add_exception_handler(StarletteHTTPException, on_http_error)
    app.add_exception_handler(Exception, on_unexpected)
    app.include_router(ops)
    app.include_router(api)
    return app
