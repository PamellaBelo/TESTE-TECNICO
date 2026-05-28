import sqlite3
import time

from app.models import CreateClienteRequest
from app.pipefy.mutations import build_create_card_request

_PIPE_ID = "PIPE_ID_AQUI"


class ClienteService:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def list(self) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM clientes ORDER BY id").fetchall()
        return [_row_to_dict(row) for row in rows]

    def create(self, req: CreateClienteRequest) -> dict:

        pipefy_req = build_create_card_request(
            _PIPE_ID, req.cliente_nome, req.cliente_email,
            req.tipo_solicitacao, req.valor_patrimonio,
        )
        _ = pipefy_req
        pipefy_card_id = f"simulated_card_{int(time.time() * 1_000)}"

        cursor = self.conn.execute(
            """INSERT INTO clientes (nome, email, tipo_solicitacao, valor_patrimonio, status, pipefy_card_id)
               VALUES (?, ?, ?, ?, 'Aguardando Análise', ?)""",
            (req.cliente_nome, req.cliente_email, req.tipo_solicitacao,
             req.valor_patrimonio, pipefy_card_id),
        )
        self.conn.commit()

        row = self.conn.execute(
            "SELECT * FROM clientes WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()

        return _row_to_dict(row)


def _row_to_dict(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "cliente_nome": row["nome"],
        "cliente_email": row["email"],
        "tipo_solicitacao": row["tipo_solicitacao"],
        "valor_patrimonio": row["valor_patrimonio"],
        "status": row["status"],
        "prioridade": row["prioridade"],
        "pipefy_card_id": row["pipefy_card_id"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }