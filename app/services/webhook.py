import sqlite3

from app.models import WebhookRequest
from app.pipefy.mutations import build_update_card_field_request


class DuplicateEventError(Exception):
    pass


class ClienteNotFoundError(Exception):
    pass


class WebhookService:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def process_card_updated(self, req: WebhookRequest) -> None:
        row = self.conn.execute(
            "SELECT COUNT(*) AS cnt FROM webhook_events WHERE event_id = ?",
            (req.event_id,),
        ).fetchone()
        if row["cnt"] > 0:
            raise DuplicateEventError("evento já processado")

        # Busca o cliente pelo e-mail.
        cliente = self.conn.execute(
            "SELECT * FROM clientes WHERE email = ?", (req.cliente_email,)
        ).fetchone()
        if not cliente:
            raise ClienteNotFoundError("cliente não encontrado")

        prioridade = (
            "prioridade_alta"
            if cliente["valor_patrimonio"] >= 200_000
            else "prioridade_normal"
        )


        status_req = build_update_card_field_request(req.card_id, "status", "Processado")
        prio_req = build_update_card_field_request(req.card_id, "prioridade", prioridade)
        _, _ = status_req, prio_req

        try:
            self.conn.execute(
                """UPDATE clientes
                   SET status = 'Processado', prioridade = ?, updated_at = datetime('now')
                   WHERE id = ?""",
                (prioridade, cliente["id"]),
            )
            self.conn.execute(
                "INSERT INTO webhook_events (event_id, card_id) VALUES (?, ?)",
                (req.event_id, req.card_id),
            )
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise
