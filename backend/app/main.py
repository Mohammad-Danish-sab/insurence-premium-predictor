from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routes import auth, predict, history, admin
from app.database import connect_db, disconnect_db
from slowapi.errors import RateLimitExceeded
from contextlib import asynccontextmanager
from app.config import settings
from app.middleware.rate_limiter import limiter, rate_limit_exceeded_handler


@asynccontextmanager
async def lifespan(app: FastAPI):
    await connect_db()       
    yield
    await disconnect_db() 


app = FastAPI(
    title="Insurance Premium Prediction API",
    description="AI-powered insurance premium predictor",
    version="1.0.0",
    lifespan=lifespan
)

origins = [
    "http://localhost:5173",    
    "http://localhost:3000",   
    "http://127.0.0.1:5173",
    "http://127.0.0.1:3000",
    "https://insurence-premium-predictor.vercel.app",
]

if settings.CORS_ORIGINS:
    origins.extend(
        origin.strip()
        for origin in settings.CORS_ORIGINS.split(",")
        if origin.strip()
    )

origins = list(dict.fromkeys(origins))

# Vercel creates a different deployment URL for each git preview.
# Restrict previews to this project's Vercel team scope.
vercel_preview_regex = (
    r"https://insurence-premium-pred(?:-[a-z0-9-]+)?"
    r"-mohammad-danish-sabs-projects\.vercel\.app"
)

# CORS for React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_origin_regex=vercel_preview_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
    max_age=3600
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)

# # Connect to MongoDB on startup
# @app.on_event("startup")
# async def startup():
#     await connect_db()

# Register routes
app.include_router(auth.router,    prefix="/api/auth",    tags=["Auth"])
app.include_router(predict.router, prefix="/api/predict", tags=["Prediction"])
app.include_router(history.router, prefix="/api/history", tags=["History"])
app.include_router(admin.router,   prefix="/api/admin",   tags=["Admin"])

@app.get("/", tags=[" Root"])
async def root():
    return {
        "app":     settings.APP_NAME,
        "version": "1.0.0",
        "status":  "running ",
        "docs":    "/docs",
        "redoc":   "/redoc"
    }

@app.get("/health", tags=["Root"])
async def health_check():
    return {"status": "healthy"}