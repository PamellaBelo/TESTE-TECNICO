from typing import Optional
from pydantic import BaseModel, EmailStr, Field


class CreateClienteRequest(BaseModel):
    cliente_nome: str
    cliente_email: EmailStr
    tipo_solicitacao: str
    valor_patrimonio: float = Field(gt=0)


class ClienteResponse(BaseModel):
    id: int
    cliente_nome: str
    cliente_email: str
    tipo_solicitacao: str
    valor_patrimonio: float
    status: str
    prioridade: Optional[str] = None
    pipefy_card_id: Optional[str] = None
    created_at: str
    updated_at: str


class WebhookRequest(BaseModel):
    event_id: str
    card_id: str
    cliente_email: str
    timestamp: str
