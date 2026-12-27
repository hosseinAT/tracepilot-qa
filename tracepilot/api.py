"""Small HTTP surface. Never include a question in the URL or in error payloads."""

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .agents import investigate
from .auth import mode, principal, verifier
from .domain import Answer, Principal, Question
from .encoder import Encoder
from .privacy import safe
from .store import Store

UI = Path(__file__).parent / "ui"


bearer = HTTPBearer(auto_error=False, description="OIDC access token with trace.qa or trace.ops")


def authorize(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Principal:
    authorization = f"Bearer {credentials.credentials}" if credentials else None
    try:
        return principal(authorization)
    except PermissionError as exc:
        raise HTTPException(401, "Zugriff verweigert", headers={"WWW-Authenticate": "Bearer"}) from exc


def create_app(store: Store | None = None):
    @asynccontextmanager
    async def life(app):
        if mode() == "oidc":
            verifier()
        app.state.db = store or Store(Encoder())
        app.state.gate = asyncio.Semaphore(6)
        try:
            yield
        finally:
            if store is None:
                app.state.db.close()

    app = FastAPI(
        title="TracePilot QA",
        version="1.0.0",
        lifespan=life,
        redoc_url=None,
        docs_url="/docs" if mode() == "demo" else None,
    )

    @app.middleware("http")
    async def headers(request: Request, call_next):
        if request.method == "POST":
            length = request.headers.get("content-length", "")
            if not length.isdigit() or len(length) > 6 or int(length) > 8192:
                return JSONResponse({"detail": "Größe unzulässig"}, status_code=413)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path != "/docs":
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'"
            )
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return JSONResponse({"detail": "Eingabe prüfen"}, status_code=422)

    @app.get("/v1/examples")
    def samples():
        from .offline import summary

        return summary()

    @app.get("/healthz")
    def health():
        return {"ok": True}

    @app.get("/readyz")
    def ready():
        if not app.state.db.ready():
            raise HTTPException(503, "Index leer")
        return {"ready": True, "auth": mode()}

    @app.post("/v1/investigate", response_model=Answer)
    async def answer(payload: Question, who: Annotated[Principal, Depends(authorize)]):
        try:
            safe(payload.question)
        except ValueError as exc:
            raise HTTPException(422, "Eingabe prüfen") from exc
        if app.state.gate.locked():
            raise HTTPException(429, "Ausgelastet")
        try:
            async with app.state.gate:
                return await investigate(app.state.db, who, payload)
        except Exception as exc:
            raise HTTPException(503, "Analyse derzeit nicht verfügbar") from exc

    @app.get("/", include_in_schema=False)
    def home():
        return FileResponse(UI / "index.html")

    @app.get("/assets/{name}", include_in_schema=False)
    def asset(name: str):
        if name not in {"app.js", "style.css"}:
            raise HTTPException(404)
        return FileResponse(UI / name)

    return app
