import json
import logging
from http import HTTPStatus

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app import auth, friends, payment_api

log = logging.getLogger("countmein")
log.setLevel(logging.INFO)
if not log.handlers:
    log.addHandler(logging.StreamHandler())

api = APIRouter(prefix="/api/v1")
api.include_router(auth.router)
api.include_router(friends.router)
api.include_router(payment_api.router)


def error(status: int, code: str, message: str, headers=None):
    return JSONResponse(
        {"error": {"code": code, "message": message}},
        status_code=status,
        headers=headers,
    )


def create_app():
    app = FastAPI(title="CountMeIn")
    app.include_router(api)
    app.add_api_route("/", friends.home, include_in_schema=False)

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
        log.info(json.dumps({
            "event": "request",
            "method": request.method,
            "route": getattr(request.scope.get("route"), "path", "unknown"),
            "status": response.status_code,
        }))
        return response

    return app


app = create_app()
