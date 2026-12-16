import asyncio
import json
import logging
import time
from contextlib import asynccontextmanager
from http import HTTPStatus

from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
)
from starlette.exceptions import HTTPException

from app import auth, db, friends, lifecycle, payment_api, payment_pages

log = logging.getLogger("countmein")
log.setLevel(logging.INFO)
if not log.handlers:
    log.addHandler(logging.StreamHandler())

api = APIRouter(prefix="/api/v1")
api.include_router(auth.router)
api.include_router(friends.router)
api.include_router(payment_api.router)
api.include_router(payment_api.simulator)


def error(status: int, code: str, message: str, headers=None):
    return JSONResponse(
        {"error": {"code": code, "message": message}},
        status_code=status,
        headers=headers,
    )


def sweep():
    with db.sessions().begin() as session:
        lifecycle.expire_due(session)


@asynccontextmanager
async def lifespan(app):
    stop = asyncio.Event()

    async def worker():
        while not stop.is_set():
            try:
                await asyncio.to_thread(sweep)
            except Exception as exc:
                log.error(json.dumps({"event": "expiry_failed", "type": type(exc).__name__}))
            try:
                await asyncio.wait_for(stop.wait(), timeout=5)
            except TimeoutError:
                pass

    task = asyncio.create_task(worker())
    try:
        yield
    finally:
        stop.set()
        await task


def create_app(*, background=False):
    app = FastAPI(title="CountMeIn", lifespan=lifespan if background else None)
    app.include_router(api)
    app.include_router(payment_pages.router)
    app.add_api_route("/", friends.home, include_in_schema=False)
    registry = CollectorRegistry()
    requests = Counter("countmein_http_requests", "HTTP responses", ["route", "status"], registry=registry)
    latency = Histogram("countmein_http_duration_seconds", "Seconds until response headers",
                        ["route"], buckets=(.001, .0025, .005, .01, .025, .05, .1, .25, .5, 1, 2.5, 5, 10),
                        registry=registry)

    @app.get("/metrics", include_in_schema=False)
    def metrics():
        return Response(generate_latest(registry), media_type=CONTENT_TYPE_LATEST)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        return error(exc.status_code, f"http_{exc.status_code}",
                     HTTPStatus(exc.status_code).phrase, exc.headers)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, exc):
        return error(422, "validation_error", "Invalid request")

    @app.middleware("http")
    async def log_request(request: Request, call_next):
        started = time.perf_counter()
        try:
            origin = request.headers.get("origin")
            unsafe = request.method not in {"GET", "HEAD", "OPTIONS"}
            # Browsers send Origin on POST. Non-browser clients can use JSON
            # or an explicit header, neither of which HTML forms can send.
            json_body = request.headers.get("content-type", "").split(";")[0].strip().lower() == "application/json"
            if unsafe and (
                (origin is not None and origin != str(request.base_url).rstrip("/"))
                or (origin is None and not json_body and request.headers.get("x-csrf") != "1")
            ):
                response = error(403, "csrf", "Forbidden")
            else:
                response = await call_next(request)
        except Exception as exc:
            log.error(json.dumps({"event": "exception", "type": type(exc).__name__}))
            response = error(500, "internal_error", "Internal server error")
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Frame-Options"] = "DENY"
        # Included FastAPI routers keep their full template in the effective context.
        context = request.scope.get("fastapi", {}).get("effective_route_context")
        route = getattr(context or request.scope.get("route"), "path", "unknown")
        if request.url.path != "/metrics":
            requests.labels(route, str(response.status_code)).inc()
            latency.labels(route).observe(time.perf_counter() - started)
        log.info(json.dumps({
            "event": "request",
            "method": request.method,
            "route": route,
            "status": response.status_code,
        }))
        return response

    return app


app = create_app(background=True)
