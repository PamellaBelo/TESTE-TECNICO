from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.database import DATABASE_URL, create_connection, migrate
from app.routers import cliente, webhook


@asynccontextmanager
async def lifespan(app: FastAPI):
    conn = create_connection(DATABASE_URL)
    migrate(conn)
    conn.close()
    yield


app = FastAPI(title="Mundo Invest API", lifespan=lifespan)
app.include_router(cliente.router)
app.include_router(webhook.router)
