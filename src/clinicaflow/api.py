"""Local aggregate-query HTTP API for a protected ClinicalLens snapshot."""

import logging
import os
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

from clinicaflow.cohort import MIN_REPORT_COUNT
from clinicaflow.privacy import RESEARCH_UNITS
from clinicaflow.query_api_store import QueryStore
from clinicaflow.storage import StorageError

AUDIT_LOG = logging.getLogger("clinicaflow.audit")


class QueryParameters(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DiagnosisQuery(QueryParameters):
    code: Annotated[str, Field(pattern=r"^[1-9][0-9]{5,17}$", max_length=18)]


class DrugQuery(QueryParameters):
    drug: Annotated[str, Field(pattern=r"^(metformin|[1-9][0-9]{0,7})$", max_length=9)]


class LabQuery(QueryParameters):
    code: Annotated[str, Field(pattern=r"^[0-9]{1,7}-[0-9]$", max_length=9)]
    unit: Annotated[str, Field(min_length=1, max_length=24)]
    op: Literal["gt", "gte", "lt", "lte", "eq"]
    value: Annotated[
        str, Field(pattern=r"^[+-]?[0-9]{1,9}(\.[0-9]{1,9})?$", max_length=20)
    ]

    @field_validator("unit")
    @classmethod
    def approved_unit(cls, value: str) -> str:
        if value not in RESEARCH_UNITS:
            raise ValueError("Unsupported unit.")
        return value


class CountResponse(BaseModel):
    count: Annotated[int, Field(ge=MIN_REPORT_COUNT)]


ERROR_RESPONSES = {
    403: {"description": "Count suppressed"},
    422: {"description": "Invalid query parameters"},
    503: {"description": "Configured snapshot unavailable"},
}


def create_app(store: QueryStore | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.query_store = (
            store if store is not None else QueryStore.from_environment()
        )
        yield

    app = FastAPI(title="ClinicalLens Aggregate API", lifespan=lifespan)
    if os.environ.get("CLINICAFLOW_HOSTED_DEMO") != "1":
        app.add_middleware(
            TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"]
        )

    @app.middleware("http")
    async def private_responses(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        params = request.query_params
        if len(params.multi_items()) != len(params):
            response = JSONResponse(
                {"detail": "Invalid query parameters."}, status_code=422
            )
        else:
            response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_query(
        _request: Request, _error: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse({"detail": "Invalid query parameters."}, status_code=422)

    @app.exception_handler(StorageError)
    async def unavailable(_request: Request, _error: StorageError) -> JSONResponse:
        return JSONResponse(
            {"detail": "The configured snapshot is unavailable."}, status_code=503
        )

    @app.get("/")
    def status() -> dict[str, object]:
        return {
            "service": "ClinicalLens Aggregate API",
            "message": "Backend is live!",
            "status": "ok",
            "minimum_count": MIN_REPORT_COUNT,
            "endpoints": [
                "/counts/diagnosis",
                "/counts/drug",
                "/counts/lab",
            ],
            "docs": "/docs",
        }

    @app.get("/counts/diagnosis", responses=ERROR_RESPONSES)
    def diagnosis(
        request: Request, query: Annotated[DiagnosisQuery, Query()]
    ) -> CountResponse:
        count = request.app.state.query_store.diagnosis(query.code)
        return _respond(count, "diagnosis")

    @app.get("/counts/drug", responses=ERROR_RESPONSES)
    def drug(request: Request, query: Annotated[DrugQuery, Query()]) -> CountResponse:
        count = request.app.state.query_store.drug(query.drug)
        return _respond(count, "drug")

    @app.get("/counts/lab", responses=ERROR_RESPONSES)
    def lab(request: Request, query: Annotated[LabQuery, Query()]) -> CountResponse:
        count = request.app.state.query_store.lab(
            query.code, query.unit, query.op, Decimal(query.value)
        )
        return _respond(count, "lab")

    return app


def _respond(
    count: int | None, kind: Literal["diagnosis", "drug", "lab"]
) -> CountResponse:
    if count is None or count < MIN_REPORT_COUNT:
        AUDIT_LOG.info("aggregate_refused kind=%s reason=minimum_count", kind)
        raise HTTPException(status_code=403, detail="Count suppressed.")
    return CountResponse(count=count)


app = create_app()


if __name__ == "__main__":
    import uvicorn

    AUDIT_LOG.setLevel(logging.INFO)
    AUDIT_LOG.addHandler(logging.StreamHandler())
    AUDIT_LOG.propagate = False

    uvicorn.run(
        app,
        host="127.0.0.1",
        port=8000,
        access_log=False,
        server_header=False,
        proxy_headers=False,
    )
