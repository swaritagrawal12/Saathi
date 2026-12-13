import asyncio
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.alerts.email import ResendEmailNotifier
from app.api.benchmark import router as benchmark_router
from app.api.calls import router as calls_router
from app.api.chat import router as chat_router
from app.api.dashboard import router as dashboard_router
from app.api.pairing import router as pairing_router
from app.api.scheduler import router as scheduler_router
from app.api.transcribe import router as transcribe_router
from app.api.tts import router as tts_router
from app.config import get_settings
from app.scheduler.dispatchers import get_outbound_dispatcher
from app.scheduler.service import PostgresSchedulerStore, SchedulerService

logger = logging.getLogger(__name__)


class HealthResponse(BaseModel):
    status: str
    environment: str
    llm_provider: str


def create_app() -> FastAPI:
    """Create and configure the FastAPI application with background scheduler."""
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        stop_event = asyncio.Event()
        worker_task: asyncio.Task[None] | None = None

        async def _scheduler_loop() -> None:
            poll_interval = max(5, settings.scheduler_poll_seconds)
            store = PostgresSchedulerStore(settings.database_url)
            dispatcher = get_outbound_dispatcher(settings)
            notifier = ResendEmailNotifier(
                api_key=settings.resend_api_key,
                from_email=settings.alert_from_email,
            )
            service = SchedulerService(
                store=store,
                dispatcher=dispatcher,
                grace_minutes=settings.scheduler_grace_minutes,
                notifier=notifier,
                fallback_email=settings.alert_fallback_email,
            )
            # Initial pass shortly after startup, then steady periodic ticks
            while not stop_event.is_set():
                try:
                    summary = await asyncio.to_thread(service.tick)
                    if summary.dispatched_count or summary.missed_count:
                        logger.info(
                            "Scheduler tick: planned=%d dispatched=%d missed=%d",
                            summary.planned_count,
                            summary.dispatched_count,
                            summary.missed_count,
                        )
                except Exception:
                    logger.warning("Background scheduler tick error", exc_info=True)
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=poll_interval)
                except asyncio.TimeoutError:
                    continue

        if settings.scheduler_enabled and settings.database_url and settings.app_env != "test":
            worker_task = asyncio.create_task(_scheduler_loop())

        try:
            yield
        finally:
            stop_event.set()
            if worker_task is not None:
                worker_task.cancel()
                try:
                    await worker_task
                except asyncio.CancelledError:
                    pass

    app = FastAPI(title="Saathi API", version="0.1.0", lifespan=lifespan)

    @app.middleware("http")
    async def json_error_guard(request: Request, call_next):
        try:
            return await call_next(request)
        except Exception as exc:
            logger.exception("Unhandled backend exception on %s: %s", request.url.path, exc)
            return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    configured_origins = [
        origin.strip().rstrip("/")
        for origin in settings.allowed_origins.split(",")
        if origin.strip()
    ]
    allow_origins = [
        "http://localhost:3000",
        "http://localhost",
        "https://localhost",
        "capacitor://localhost",
        *configured_origins,
    ]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=allow_origins,
        allow_origin_regex=(
            r"^(?:https://[a-zA-Z0-9-]+\.vercel\.app|"
            r"https?://(localhost|127\.0\.0\.1|10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+)(:\d+)?)$"
        ),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-TTS-Model", "X-TTS-Latency-Ms", "X-TTS-Cache"],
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
    app.include_router(pairing_router)
    app.include_router(scheduler_router)
    app.include_router(transcribe_router)
    app.include_router(tts_router)
    app.include_router(benchmark_router)

    return app


app = create_app()
