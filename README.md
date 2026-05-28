# Mundo Invest — Client Management & Pipefy Integration (Python)

API em Python com FastAPI para gerenciamento de clientes e integração com o Pipefy via GraphQL (simulada localmente com SQLite).

---

## Pré-requisitos

- Python 3.10+
- pip

---

## Execução local

```bash
# 1. Instalar dependências
pip install -r requirements.txt

# 2. Rodar a aplicação (banco criado automaticamente como clientes.db)
uvicorn app.main:app --reload --port 8080

# Variável opcional para outro banco:
DATABASE_URL=outro.db uvicorn app.main:app --port 8080
```

A API expõe documentação interativa automática em:
- Swagger UI: http://localhost:8080/docs
- ReDoc: http://localhost:8080/redoc

---

## Rodar os testes

```bash
pytest tests/ -v
```

Os testes usam SQLite em memória (`:memory:`), sem necessidade de banco externo.

---

## Endpoints

### POST /clientes — Criar cliente

Valida os campos via Pydantic, persiste com status `"Aguardando Análise"` e simula a mutation `createCard` do Pipefy.

```bash
curl -s -X POST http://localhost:8080/clientes \
  -H "Content-Type: application/json" \
  -d '{
    "cliente_nome":      "João Silva",
    "cliente_email":     "joao.silva@example.com",
    "tipo_solicitacao":  "Atualização cadastral",
    "valor_patrimonio":  250000
  }' | python3 -m json.tool
```

**Resposta de sucesso (201):**
```json
{
  "id": 1,
  "cliente_nome": "João Silva",
  "cliente_email": "joao.silva@example.com",
  "tipo_solicitacao": "Atualização cadastral",
  "valor_patrimonio": 250000.0,
  "status": "Aguardando Análise",
  "pipefy_card_id": "simulated_card_1748000000000",
  "prioridade": null,
  "created_at": "2026-05-18 12:00:00",
  "updated_at": "2026-05-18 12:00:00"
}
```

**Resposta de erro (422) — e-mail inválido:**
```json
{
  "detail": [
    {
      "type": "value_error",
      "loc": ["body", "cliente_email"],
      "msg": "value is not a valid email address"
    }
  ]
}
```

---

### POST /webhooks/pipefy/card-updated — Webhook de atualização de card

```bash
curl -s -X POST http://localhost:8080/webhooks/pipefy/card-updated \
  -H "Content-Type: application/json" \
  -d '{
    "event_id":      "evt_123",
    "card_id":       "card_456",
    "cliente_email": "joao.silva@example.com",
    "timestamp":     "2026-05-18T12:00:00Z"
  }' | python3 -m json.tool
```

**Resposta de sucesso (200):**
```json
{ "status": "processado" }
```

**Resposta de erro (409) — evento duplicado:**
```json
{ "detail": "evento já processado" }
```

**Resposta de erro (404) — cliente não encontrado:**
```json
{ "detail": "cliente não encontrado" }
```

---

## Regra de prioridade

| `valor_patrimonio`    | Prioridade          |
|-----------------------|---------------------|
| >= 200.000            | `prioridade_alta`   |
| < 200.000             | `prioridade_normal` |

---

## Mutations GraphQL (Pipefy)

As mutations estão em `app/pipefy/mutations.py` seguindo a especificação oficial do Pipefy. Em produção seriam enviadas via `httpx.post("https://api.pipefy.com/graphql", json=dataclasses.asdict(req))` com `Authorization: Bearer <token>`.

**createCard** — chamada no `POST /clientes`:
```graphql
mutation CreateCard($input: CreateCardInput!) {
  createCard(input: $input) {
    card {
      id
      title
    }
  }
}
```

**updateCardField** — chamada 2x no webhook (status + prioridade):
```graphql
mutation UpdateCardField($input: UpdateCardFieldInput!) {
  updateCardField(input: $input) {
    card {
      id
    }
    success
  }
}
```

---

## Visão de Produção (AWS) — Opcional

### Arquitetura proposta

```
Internet → API Gateway → Lambda (Python + Mangum)
                              ├── RDS PostgreSQL (clientes + webhook_events)
                              └── SQS FIFO (deduplicação de webhooks)
```

**Detalhamento:**

- **API Gateway + Lambda com Mangum**: o `Mangum` é um adapter que converte eventos ASGI (FastAPI) para o formato Lambda. O mesmo código roda local com `uvicorn` e em produção na Lambda sem alteração.

- **RDS PostgreSQL (Multi-AZ)**: substitui o SQLite. Trocar o driver é simples — basta substituir `sqlite3` por `psycopg2` ou `asyncpg`. O SQLAlchemy Core (sem ORM) permite manter as queries explícitas.

- **SQS FIFO para webhooks**: `MessageDeduplicationId = event_id` garante entrega exactly-once antes mesmo de chegar na Lambda, eliminando a necessidade do `COUNT(*)` de idempotência em casos de burst de retries do Pipefy.

- **Cold start**: Python Lambda tem cold start de ~300-500ms (vs ~10ms do Go). Para latência crítica, usar Lambda Snapstart (Java) ou reescrever o endpoint crítico em Go. Para o webhook (processamento assíncrono via SQS), o cold start é irrelevante.

- **Observabilidade**: AWS X-Ray com `aws_xray_sdk` para rastrear chamadas ao Pipefy e ao banco; CloudWatch Insights para queries nos logs estruturados do `uvicorn`.
