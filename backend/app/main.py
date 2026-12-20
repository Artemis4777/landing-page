import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routes.author_posts import router as author_posts_router
from app.routes.author_images import router as author_images_router
from app.routes.auth import router as auth_router
from app.routes.posts import router as posts_router
from app.schemas import HealthResponse

cors_origins = [
    origin.strip()
    for origin in os.getenv("CORS_ALLOWED_ORIGINS", "http://localhost:3000").split(",")
    if origin.strip()
]

app = FastAPI(
    title="Landing Page API",
    description="Public blog reads and private author post management.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(posts_router)
app.include_router(auth_router)
app.include_router(author_posts_router)
if os.getenv("PRIVATE_EDITOR") != "true":
    app.include_router(author_images_router)


@app.get("/", response_model=HealthResponse)
def root() -> HealthResponse:
    return HealthResponse(status="ok", message="Landing page API is running.")


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok", message="Healthy.")
