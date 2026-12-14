from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.insights import router as insights_router
from app.api.meetings import router as meetings_router


def create_app() -> FastAPI:
    app = FastAPI(title="AI Conversation Intelligence", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:4200"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health", tags=["health"])
    async def health() -> dict:
        return {"status": "ok"}

    app.include_router(meetings_router)
    app.include_router(insights_router)
    return app


app = create_app()
