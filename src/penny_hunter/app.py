from contextlib import asynccontextmanager

from fastapi import FastAPI

from .api.routes import router as api_router
from .db import init_db
from .scheduler import shutdown as scheduler_shutdown
from .scheduler import start as scheduler_start


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    scheduler_start()
    try:
        yield
    finally:
        scheduler_shutdown()


app = FastAPI(title="Penny Hunter", lifespan=lifespan)
app.include_router(api_router)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}
