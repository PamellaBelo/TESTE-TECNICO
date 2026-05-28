import os
import sqlite3
from typing import Generator

DATABASE_URL = os.getenv("DATABASE_URL", "clientes.db")


def create_connection(dsn: str) -> sqlite3.Connection:
    conn = sqlite3.connect(dsn, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def migrate(conn: sqlite3.Connection) -> None:
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS clientes (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            nome             TEXT    NOT NULL,
            email            TEXT    NOT NULL UNIQUE,
            tipo_solicitacao TEXT    NOT NULL,
            valor_patrimonio REAL    NOT NULL,
            status           TEXT    NOT NULL DEFAULT 'Aguardando Análise',
            prioridade       TEXT,
            pipefy_card_id   TEXT,
            created_at       DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at       DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS webhook_events (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id     TEXT    NOT NULL UNIQUE,
            card_id      TEXT    NOT NULL,
            processed_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );
    """)


def get_db() -> Generator[sqlite3.Connection, None, None]:
    conn = create_connection(DATABASE_URL)
    try:
        yield conn
    finally:
        conn.close()
