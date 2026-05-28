import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from app.database import get_db
from app.models import WebhookRequest
from app.services.webhook import (
    ClienteNotFoundError,
    DuplicateEventError,
    WebhookService,
)

router = APIRouter()


@router.post("/webhooks/pipefy/card-updated")
def card_updated(
    req: WebhookRequest,
    conn: sqlite3.Connection = Depends(get_db),
):
    try:
        WebhookService(conn).process_card_updated(req)
    except DuplicateEventError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except ClienteNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"status": "processado"}
