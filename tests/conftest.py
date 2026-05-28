import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.database import get_db, migrate
from app.main import app
from app.services.cliente import ClienteService
from app.services.webhook import WebhookService


@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:", check_same_thread=False)
    c.row_factory = sqlite3.Row
    migrate(c)
    yield c
    c.close()


@pytest.fixture
def cliente_svc(conn):
    return ClienteService(conn)


@pytest.fixture
def webhook_svc(conn):
    return WebhookService(conn)


@pytest.fixture
def http_client(conn):
    def override_db():
        yield conn

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
