from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

import os

from app.routers import predict, proteins, auth, sharing
from app.db.database import engine, Base
from app.core.limiter import limiter

# Disable interactive API docs in production (hides /docs, /redoc, /openapi.json)
_disable_docs = os.getenv("DISABLE_OPENAPI", "true").lower() == "true"

app = FastAPI(
    title="Glycosylation Site Predictor",
    description="Predict N-linked and O-linked glycosylation sites in protein sequences",
    version="0.2.0",
    docs_url=None if _disable_docs else "/docs",
    redoc_url=None if _disable_docs else "/redoc",
    openapi_url=None if _disable_docs else "/openapi.json",
)

# Rate limiting
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://localhost:5173",
        "http://glycoworkbench.mmri.olemiss.edu:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


@app.get("/health")
async def health_check():
    return {"status": "healthy"}


# Auth routes
app.include_router(auth.router, prefix="/api/auth", tags=["authentication"])

# Prediction routes
app.include_router(predict.router, prefix="/api", tags=["predictions"])

# Protein routes
app.include_router(proteins.router, prefix="/api", tags=["proteins"])

# Sharing routes
app.include_router(sharing.router, prefix="/api", tags=["sharing"])
