"""FastAPI application entrypoint for LearnSphere AI."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.assessments import router as assessments_router
from app.api.routes.diagrams import router as diagrams_router
from app.api.routes.documents import router as documents_router
from app.api.routes.jobs import router as jobs_router
from app.api.routes.knowledge_network import router as knowledge_network_router
from app.api.routes.learning_space import router as learning_space_router
from app.api.routes.tutor import router as tutor_router
from app.core.config import get_settings


def create_app() -> FastAPI:
    """Build and configure the FastAPI application."""
    settings = get_settings()

    app = FastAPI(
        title="LearnSphere AI Backend",
        description="Document Intelligence and Adaptive Summary Book API",
        version="0.1.0",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(documents_router)
    app.include_router(diagrams_router)
    app.include_router(jobs_router)
    app.include_router(knowledge_network_router)
    app.include_router(learning_space_router)
    app.include_router(assessments_router)
    app.include_router(tutor_router)

    @app.get("/health", tags=["Health"])
    def health_check() -> dict[str, str]:
        """Basic liveness check."""
        return {"status": "ok", "service": "learnsphere-ai-backend"}

    return app


app = create_app()
