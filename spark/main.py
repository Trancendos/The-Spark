from fastapi import FastAPI
from spark.core.db import Base, engine
from spark.core.migrations import run_migrations
from spark.api.routes import router
from spark.api.fleet import router as fleet_router
from spark.core.auth import ApiAuthMiddleware
from spark.web.dashboard import dashboard_html

Base.metadata.create_all(bind=engine)
run_migrations(engine)  # adds columns/unique indexes that create_all cannot add to an existing database

app = FastAPI(
    title="The Spark",
    description="Autonomous Engineering Intelligence, Turing's Hub multi-AI fabric, Repair & Assurance Centre powered by Imfy",
    version="0.6.0",
)
app.include_router(router, prefix="/api")
app.include_router(fleet_router, prefix="/api")
# Default-deny bearer auth over every /api route (docs/security/API-AUTH.md).
# Fail-closed: with no SPARK_API_TOKEN configured the API answers 503.
app.add_middleware(ApiAuthMiddleware)


@app.get("/", response_class=None)
def root():
    return dashboard_html()
