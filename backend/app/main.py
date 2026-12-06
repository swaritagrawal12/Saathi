from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.api.benchmark import router as benchmark_router
from app.api.calls import router as calls_router
from app.api.chat import router as chat_router
from app.api.dashboard import router as dashboard_router
from app.api.transcribe import router as transcribe_router
from app.api.tts import router as tts_router
from app.config import get_settings


class HealthResponse(BaseModel):
    status: str
    environment: str
    llm_provider: str


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    app = FastAPI(title="Saathi API", version="0.1.0")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-TTS-Model", "X-TTS-Latency-Ms"],
    )

    @app.get("/health", response_model=HealthResponse)
    async def health() -> HealthResponse:
        return HealthResponse(
            status="ok",
            environment=settings.app_env,
            llm_provider=settings.llm_provider,
        )

    app.include_router(chat_router)
    app.include_router(calls_router)
    app.include_router(dashboard_router)
    app.include_router(transcribe_router)
    app.include_router(tts_router)
    app.include_router(benchmark_router)

    return app


app = create_app()
