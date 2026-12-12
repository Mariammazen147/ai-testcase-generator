"""FastAPI app: REST endpoints plus the single-page web UI.

Run with:  uvicorn tcgen.api:create_app --factory   (or: tcgen serve)
"""

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from tcgen import __version__
from tcgen.config import Settings
from tcgen.db import SuiteRepository, SuiteSummary
from tcgen.exporters import EXPORTERS, ExportFormat, export_suite, filename_for
from tcgen.models import CaseType, Priority, Technique, TestSuite
from tcgen.service import PROVIDERS, generate_suite

STATIC_DIR = Path(__file__).parent / "web" / "static"


class GenerateRequest(BaseModel):
    story: str = Field(min_length=10, max_length=20_000)
    provider: Literal["auto", "rule-based", "ollama", "openai"] | None = None


class SavedSuite(BaseModel):
    id: int


def _download(suite: TestSuite, fmt: ExportFormat) -> Response:
    return Response(
        content=export_suite(suite, fmt),
        media_type=EXPORTERS[fmt].media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename_for(suite, fmt)}"'},
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    repository = SuiteRepository(settings.database_url)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        repository.close()

    app = FastAPI(
        lifespan=lifespan,
        title="AI Test Case Generator",
        version=__version__,
        description="Turn user stories into structured, reviewable test cases.",
    )

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "version": __version__, "default_provider": settings.provider}

    @app.get("/api/options")
    def options() -> dict:
        """Allowed values, so the web UI never hard-codes them."""
        return {
            "providers": list(PROVIDERS),
            "priorities": [p.value for p in Priority],
            "types": [t.value for t in CaseType],
            "techniques": [{"value": t.value, "label": t.label} for t in Technique],
            "formats": [f.value for f in ExportFormat],
        }

    @app.post("/api/generate")
    def generate(request: GenerateRequest) -> TestSuite:
        try:
            return generate_suite(request.story, request.provider, settings)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/export/{fmt}")
    def export(fmt: ExportFormat, suite: TestSuite) -> Response:
        """Export a suite sent by the client (e.g. after editing it in the web UI)."""
        return _download(suite, fmt)

    @app.post("/api/suites", status_code=201)
    def save(suite: TestSuite) -> SavedSuite:
        return SavedSuite(id=repository.save(suite))

    @app.get("/api/suites")
    def history(limit: int = 50) -> list[SuiteSummary]:
        return repository.history(limit=min(max(limit, 1), 200))

    def _get_or_404(suite_id: int) -> TestSuite:
        suite = repository.get(suite_id)
        if suite is None:
            raise HTTPException(status_code=404, detail=f"Suite {suite_id} not found")
        return suite

    @app.get("/api/suites/{suite_id}")
    def get_suite(suite_id: int) -> TestSuite:
        return _get_or_404(suite_id)

    @app.get("/api/suites/{suite_id}/export/{fmt}")
    def export_saved(suite_id: int, fmt: ExportFormat) -> Response:
        return _download(_get_or_404(suite_id), fmt)

    @app.delete("/api/suites/{suite_id}", status_code=204)
    def delete_suite(suite_id: int) -> Response:
        if not repository.delete(suite_id):
            raise HTTPException(status_code=404, detail=f"Suite {suite_id} not found")
        return Response(status_code=204)

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    return app
