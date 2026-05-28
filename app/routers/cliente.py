import sqlite3

from fastapi import APIRouter, Depends

from app.database import get_db
from app.models import CreateClienteRequest
from app.services.cliente import ClienteService

router = APIRouter()


@router.post("/clientes", status_code=201)
def create_cliente(
    req: CreateClienteRequest,
    conn: sqlite3.Connection = Depends(get_db),
):
    return ClienteService(conn).create(req)

@router.get("/clientes")
def list_clientes(conn: sqlite3.Connection = Depends(get_db)):
    return ClienteService(conn).list()