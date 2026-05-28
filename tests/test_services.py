import pytest

from app.models import CreateClienteRequest, WebhookRequest
from app.services.webhook import ClienteNotFoundError, DuplicateEventError


def _make_cliente(svc, email="joao@example.com", patrimonio=250_000):
    return svc.create(CreateClienteRequest(
        cliente_nome="João Silva",
        cliente_email=email,
        tipo_solicitacao="Atualização cadastral",
        valor_patrimonio=patrimonio,
    ))


# ---------------------------------------------------------------------------
# Teste 1: criação de cliente com payload válido e salvamento no banco
# ---------------------------------------------------------------------------

def test_create_cliente_payload_valido(cliente_svc, conn):
    cliente = _make_cliente(cliente_svc)

    assert cliente["id"] is not None
    assert cliente["status"] == "Aguardando Análise"
    assert cliente["pipefy_card_id"].startswith("simulated_card_")

    row = conn.execute(
        "SELECT COUNT(*) AS cnt FROM clientes WHERE email = 'joao@example.com'"
    ).fetchone()
    assert row["cnt"] == 1


def test_create_cliente_email_invalido(http_client):
    res = http_client.post("/clientes", json={
        "cliente_nome": "Teste",
        "cliente_email": "nao-e-um-email",
        "tipo_solicitacao": "X",
        "valor_patrimonio": 1000,
    })
    assert res.status_code == 422


def test_create_cliente_campo_obrigatorio_ausente(http_client):
    res = http_client.post("/clientes", json={
        "cliente_email": "a@b.com",
        "tipo_solicitacao": "X",
        "valor_patrimonio": 1000,
    })
    assert res.status_code == 422


def test_create_cliente_patrimonio_zero_rejeitado(http_client):
    res = http_client.post("/clientes", json={
        "cliente_nome": "A",
        "cliente_email": "a@b.com",
        "tipo_solicitacao": "X",
        "valor_patrimonio": 0,
    })
    assert res.status_code == 422


# ---------------------------------------------------------------------------
# Teste 2: webhook aplica a regra de prioridade correta
# ---------------------------------------------------------------------------

def test_webhook_prioridade_alta(cliente_svc, webhook_svc, conn):
    _make_cliente(cliente_svc, patrimonio=250_000)

    webhook_svc.process_card_updated(WebhookRequest(
        event_id="evt_001",
        card_id="card_001",
        cliente_email="joao@example.com",
        timestamp="2026-05-18T12:00:00Z",
    ))

    row = conn.execute(
        "SELECT prioridade, status FROM clientes WHERE email = 'joao@example.com'"
    ).fetchone()
    assert row["prioridade"] == "prioridade_alta"
    assert row["status"] == "Processado"


def test_webhook_prioridade_normal(cliente_svc, webhook_svc, conn):
    _make_cliente(cliente_svc, email="maria@example.com", patrimonio=150_000)

    webhook_svc.process_card_updated(WebhookRequest(
        event_id="evt_002",
        card_id="card_002",
        cliente_email="maria@example.com",
        timestamp="2026-05-18T12:00:00Z",
    ))

    row = conn.execute(
        "SELECT prioridade FROM clientes WHERE email = 'maria@example.com'"
    ).fetchone()
    assert row["prioridade"] == "prioridade_normal"


def test_webhook_limite_exato_patrimonio(cliente_svc, webhook_svc, conn):
    # Exatamente 200.000 deve ser prioridade_alta
    _make_cliente(cliente_svc, email="carlos@example.com", patrimonio=200_000)

    webhook_svc.process_card_updated(WebhookRequest(
        event_id="evt_003",
        card_id="card_003",
        cliente_email="carlos@example.com",
        timestamp="2026-05-18T12:00:00Z",
    ))

    row = conn.execute(
        "SELECT prioridade FROM clientes WHERE email = 'carlos@example.com'"
    ).fetchone()
    assert row["prioridade"] == "prioridade_alta"


# ---------------------------------------------------------------------------
# Teste 3: bloqueio de event_id duplicado
# ---------------------------------------------------------------------------

def test_webhook_evento_duplicado(cliente_svc, webhook_svc):
    _make_cliente(cliente_svc)

    req = WebhookRequest(
        event_id="evt_duplicado",
        card_id="card_004",
        cliente_email="joao@example.com",
        timestamp="2026-05-18T12:00:00Z",
    )

    webhook_svc.process_card_updated(req)  # primeiro: OK

    with pytest.raises(DuplicateEventError):
        webhook_svc.process_card_updated(req)  # segundo: deve falhar


def test_webhook_cliente_nao_encontrado(webhook_svc):
    with pytest.raises(ClienteNotFoundError):
        webhook_svc.process_card_updated(WebhookRequest(
            event_id="evt_005",
            card_id="card_005",
            cliente_email="inexistente@example.com",
            timestamp="2026-05-18T12:00:00Z",
        ))


def test_webhook_via_http_evento_duplicado(http_client, cliente_svc):
    _make_cliente(cliente_svc)

    payload = {
        "event_id": "evt_http_dup",
        "card_id": "card_006",
        "cliente_email": "joao@example.com",
        "timestamp": "2026-05-18T12:00:00Z",
    }

    res1 = http_client.post("/webhooks/pipefy/card-updated", json=payload)
    assert res1.status_code == 200

    res2 = http_client.post("/webhooks/pipefy/card-updated", json=payload)
    assert res2.status_code == 409
