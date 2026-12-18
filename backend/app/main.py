from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .database import Base, engine, ensure_feedback_columns, ensure_rule_application_columns
from .routes import analytics, commerces, health, offers, rules


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    ensure_feedback_columns()
    ensure_rule_application_columns()
    yield


app = FastAPI(
    title="Dellel — assistant commerçant",
    version="1.0.0",
    description="Génération, contrôle et validation humaine d'offres commerciales locales.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(commerces.router)
app.include_router(offers.router)
app.include_router(rules.router)
app.include_router(analytics.router)
