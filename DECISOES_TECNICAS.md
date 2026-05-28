# Decisões Técnicas — Python (FastAPI) vs Java (Spring Boot) vs Go

Documento de referência técnica para apresentação do projeto Mundo Invest — versão Python.  
Cada seção contém: **O que foi feito**, **Resumo Técnico** (engenheiros) e **Resumo Sintético** (apresentação).  
Onde relevante, a comparação inclui as três linguagens.

---

## Sumário

1. [Estrutura do Projeto](#1-estrutura-do-projeto)
2. [Banco de Dados e Migrations](#2-banco-de-dados-e-migrations)
3. [Modelos de Domínio](#3-modelos-de-domínio)
4. [Validação de Entrada](#4-validação-de-entrada)
5. [Camada de Serviço](#5-camada-de-serviço)
6. [Integração Pipefy — GraphQL](#6-integração-pipefy--graphql)
7. [Idempotência](#7-idempotência)
8. [Regra de Negócio — Prioridade](#8-regra-de-negócio--prioridade)
9. [Roteamento HTTP e DI](#9-roteamento-http-e-di)
10. [Testes Automatizados](#10-testes-automatizados)
11. [Dependências e Build](#11-dependências-e-build)
12. [Tabela Comparativa — As Três Linguagens](#12-tabela-comparativa--as-três-linguagens)

---

## 1. Estrutura do Projeto

### O que foi feito

O projeto segue a estrutura convencional de aplicações FastAPI:

```
app/
  database.py      → conexão, migrations e dependency get_db
  models.py        → Pydantic models (request + response)
  main.py          → factory da aplicação + lifespan
  pipefy/
    mutations.py   → mutations GraphQL do Pipefy
  services/
    cliente.py     → lógica de criação de cliente
    webhook.py     → lógica de webhook + erros de domínio
  routers/
    cliente.py     → POST /clientes
    webhook.py     → POST /webhooks/pipefy/card-updated
tests/
  conftest.py      → fixtures pytest (conn, serviços, http_client)
  test_services.py → testes de serviço e HTTP
```

Não existe um `main.py` que compõe dependências manualmente — o FastAPI resolve isso via `Depends()`.

### Resumo Técnico

Python não tem um layout de projeto imposto por convenção forte como o Go (Standard Layout) ou por framework como o Spring (pacotes `controller`, `service`, `repository`). A estrutura adotada é orientada por responsabilidade: `routers` expõem HTTP, `services` contêm regras de negócio, `models` definem contratos. Essa divisão é idiomatic FastAPI.

A composição de dependências usa o sistema de DI nativo do FastAPI (`Depends`): cada router declara do que precisa (`conn: sqlite3.Connection = Depends(get_db)`) e o framework injeta na hora da request. Isso é mais ergonômico que o Go (injeção manual no `main`) e mais transparente que o Spring (Component Scan automático via reflection).

| Aspecto | Python (FastAPI) | Go | Spring Boot |
|---|---|---|---|
| Convenção de layout | Informal (comunidade) | Standard Go Layout | Imposta pelo framework |
| DI | `Depends()` declarativo | Manual no `main` | IoC Container automático |
| Rastreabilidade da DI | No decorator da função | No `main.go` | Espalhado em annotations |
| Arquivos por funcionalidade | ~2 (model + service) | ~3 (model + service + handler) | ~4 (Entity, DTO, Service, Repository) |

### Resumo Sintético

> Python tem a estrutura mais flexível das três. Você organiza como quiser — o FastAPI só exige que você declare dependências no decorator. Menos cerimônia que o Spring, um pouco menos explícito que o Go.

---

## 2. Banco de Dados e Migrations

### O que foi feito

Arquivo: `app/database.py`

- Driver: `sqlite3` da **stdlib Python** — zero dependência extra.
- `migrate(conn)` usa `executescript()` para criar as tabelas com `IF NOT EXISTS`.
- `get_db()` é um generator que abre/fecha a conexão por request, injetável via `Depends`.
- No lifespan da aplicação, migrations rodam uma única vez no startup.

```python
def get_db() -> Generator[sqlite3.Connection, None, None]:
    conn = create_connection(DATABASE_URL)
    try:
        yield conn
    finally:
        conn.close()

@asynccontextmanager
async def lifespan(app: FastAPI):
    conn = create_connection(DATABASE_URL)
    migrate(conn)
    conn.close()
    yield
```

### Resumo Técnico

A interface `sqlite3` do Python é síncrona e baseada em `connection/cursor`. O `row_factory = sqlite3.Row` transforma resultados em objetos acessíveis por nome de coluna (`row["email"]`), evitando índices posicionais frágeis.

O padrão generator em `get_db` é o idiom do FastAPI para recursos com ciclo de vida por request. Em contraste com o Go, onde o `*sql.DB` é um pool compartilhado, aqui cada request recebe uma conexão própria — correto para SQLite (sem pool real de conexões) e fácil de substituir por pool em produção.

Comparado ao Spring com JPA/Hibernate: o Python elimina o ORM completamente. Não há `@Entity`, não há `@Repository`, não há geração de SQL pelo framework. As queries são strings SQL explícitas — comportamento previsível, sem surpresas de N+1, sem necessidade de `@Transactional(readOnly=true)` para otimizar selects.

| Aspecto | Python (`sqlite3`) | Go (`database/sql`) | Spring Boot (JPA) |
|---|---|---|---|
| Dependência externa | Nenhuma (stdlib) | `modernc.org/sqlite` | `spring-data-jpa`, Hibernate |
| ORM | Não | Não | Sim (Hibernate) |
| SQL visível no código | Sempre | Sempre | Opcional (JPQL/HQL ou SQL nativo) |
| Migrations | Manual (`executescript`) | Manual (statements separados) | Flyway/Liquibase integrado |
| Conexão por request | Sim (generator) | Sim (pool via `*sql.DB`) | Pool automático (HikariCP) |

### Resumo Sintético

> Python e Go são iguais nesse ponto: SQL puro, sem ORM, comportamento previsível. A vantagem do Python é que `sqlite3` é stdlib — zero dependência extra para o banco. O Spring Boot tem Flyway integrado e migrations versionadas, o que é melhor para times grandes.

---

## 3. Modelos de Domínio

### O que foi feito

Arquivo: `app/models.py`

```python
class CreateClienteRequest(BaseModel):
    cliente_nome: str
    cliente_email: EmailStr
    tipo_solicitacao: str
    valor_patrimonio: float = Field(gt=0)

class WebhookRequest(BaseModel):
    event_id: str
    card_id: str
    cliente_email: str
    timestamp: str
```

Pydantic lida com parsing, validação e serialização a partir da mesma definição de classe.

### Resumo Técnico

Pydantic v2 (reescrita em Rust) é o coração do FastAPI. Uma `BaseModel` cumpre simultaneamente os papéis de: DTO de request (parsing do JSON), validador (tipos + constraints), e documentação automática (gera o schema OpenAPI). Não existe separação obrigatória entre "model de banco" e "model de API" — o desenvolvedor decide a granularidade.

O campo `EmailStr` não é um tipo nativo Python; é um tipo Pydantic que usa `email-validator` internamente. O `Field(gt=0)` injeta uma constraint `exclusiveMinimum: 0` no JSON Schema gerado, que aparece automaticamente no Swagger UI.

Em Go, o equivalente requer uma struct separada para request e validação manual por código. Em Spring Boot, requer `@NotBlank`, `@Email`, `@Min` nas anotações do DTO — declarativo como Pydantic, mas via reflection em runtime; Pydantic v2 usa geração de código Rust, sendo ordens de magnitude mais rápido na validação.

| Aspecto | Python (Pydantic v2) | Go (struct + validação manual) | Spring Boot (`@Valid`) |
|---|---|---|---|
| Validação declarativa | Sim (`EmailStr`, `Field`) | Não (código explícito) | Sim (`@Email`, `@NotNull`) |
| Schema OpenAPI automático | Sim (gerado pelo Pydantic) | Não (requer lib extra) | Sim (Springdoc/Swagger) |
| Performance de validação | Alta (Pydantic v2 em Rust) | Alta (código nativo) | Média (reflection JVM) |
| Flexibilidade | Alta (validators customizados) | Total (qualquer código) | Média (annotations) |
| Arquivos necessários | 1 (model.py) | 2 (models.go + validação) | 3 (DTO + Entity + Mapper) |

### Resumo Sintético

> Pydantic é a maior vantagem do Python nesse projeto. Uma classe define o contrato da API, valida os dados e gera a documentação Swagger — tudo junto. No Spring você precisa de annotations + uma lib de docs separada. No Go você escreve a validação na mão.

---

## 4. Validação de Entrada

### O que foi feito

A validação acontece **automaticamente** na camada HTTP pelo FastAPI + Pydantic, antes de chegar ao serviço:

```python
# models.py — a declaração já é a validação
class CreateClienteRequest(BaseModel):
    cliente_email: EmailStr        # valida formato de e-mail
    valor_patrimonio: float = Field(gt=0)  # valida > 0
    cliente_nome: str              # obrigatório (sem default)
    tipo_solicitacao: str          # obrigatório
```

Se qualquer campo falhar, FastAPI retorna `422 Unprocessable Entity` com detalhe do erro — sem nenhum código adicional no router ou no serviço.

### Resumo Técnico

O FastAPI injeta um middleware de validação em cada endpoint declarado com tipos Pydantic. O fluxo é: JSON recebido → Pydantic parseia e valida → se inválido, resposta 422 com schema de erro padronizado; se válido, o objeto tipado chega ao handler. Isso elimina completamente o `if campo == "": return error` do código Go.

A resposta de erro 422 segue um schema consistente:
```json
{
  "detail": [
    {"type": "value_error", "loc": ["body", "cliente_email"], "msg": "..."}
  ]
}
```

Em Spring Boot, o `@Valid` no controller + `BindingResult` ou `@ExceptionHandler` para `MethodArgumentNotValidException` produz resultado similar, mas requer mais código de configuração para customizar o formato da resposta. Em Go, a validação é imperativa — testável como função pura, mas exige mais código.

| Aspecto | Python (Pydantic) | Go (imperativo) | Spring Boot (`@Valid`) |
|---|---|---|---|
| Código para validar e-mail | `EmailStr` (1 tipo) | `regexp.MustCompile` + função | `@Email` (1 annotation) |
| Resposta de erro padrão | Automática (FastAPI) | Manual (writeError) | Requer `@ControllerAdvice` |
| Testabilidade | Via HTTP (422) | Unit test da função | Via MockMvc |
| Mensagens em português | Requer `@validator` custom | Trivial (string direta) | Requer `messages.properties` |

### Resumo Sintético

> No Python com FastAPI, você declara o tipo `EmailStr` e a validação existe. Não há código de validação para escrever nem testar na camada de serviço — o Pydantic faz tudo. O Spring Boot tem algo parecido com `@Email`, mas o formato de erro padrão do Spring é mais feio e precisa de mais configuração para ficar apresentável.

---

## 5. Camada de Serviço

### O que foi feito

Arquivos: `app/services/cliente.py`, `app/services/webhook.py`

Classes simples que recebem a conexão no construtor:

```python
class ClienteService:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def create(self, req: CreateClienteRequest) -> dict:
        # simula Pipefy, persiste, retorna dict
        ...
```

Erros de domínio são exceções específicas:

```python
class DuplicateEventError(Exception):
    pass

class ClienteNotFoundError(Exception):
    pass
```

### Resumo Técnico

Python usa exceções para erros de domínio — diferente do Go, que usa valores de retorno `(T, error)`. Em Python, `raise DuplicateEventError(...)` interrompe o fluxo e sobe para o router, que captura com `except` e converte em `HTTPException`. É mais conciso que o Go (sem `if err != nil { return nil, err }` em cada linha), mas pode esconder fluxos de erro se o chamador não conhecer as exceções possíveis — Python não tem checked exceptions como Java.

A função auxiliar `_row_to_dict` converte o `sqlite3.Row` (acessível por nome de coluna como `row["nome"]`) para um dict com as chaves da API (`"cliente_nome"`). Essa transformação evita vazar detalhes internos do banco para o contrato da API — o equivalente ao Mapper do Spring (mas em 5 linhas, sem biblioteca).

| Aspecto | Python | Go | Spring Boot |
|---|---|---|---|
| Erro de domínio | `raise DuplicateEventError` | `return ErrDuplicateEvent` | `throw new DomainException` |
| Checked exceptions | Não | N/A (errors são valores) | Sim (`throws` na assinatura) |
| Transação explícita | `conn.commit()` / `conn.rollback()` | `tx.Begin()` / `tx.Commit()` | `@Transactional` |
| Mapeamento banco→API | Dict manual | Struct manual | MapStruct / ModelMapper |

### Resumo Sintético

> Python usa exceções para erros de negócio, Go usa valores de retorno. Nenhum dos dois tem checked exceptions como Java — o Spring te obriga a declarar o que pode ser lançado, o que é mais documentado. A transação em Python e Go é explícita no código; no Spring fica escondida na annotation.

---

## 6. Integração Pipefy — GraphQL

### O que foi feito

Arquivo: `app/pipefy/mutations.py`

Dataclass `GraphQLRequest` + constantes com as mutations + funções construtoras:

```python
CREATE_CARD_MUTATION = """
mutation CreateCard($input: CreateCardInput!) {
  createCard(input: $input) {
    card { id title }
  }
}"""

@dataclass
class GraphQLRequest:
    query: str
    variables: dict[str, Any] = field(default_factory=dict)

def build_create_card_request(pipe_id, nome, email, tipo, patrimonio) -> GraphQLRequest:
    return GraphQLRequest(
        query=CREATE_CARD_MUTATION,
        variables={"input": {"pipe_id": pipe_id, "title": nome, ...}},
    )
```

Em produção: `httpx.post(url, json=dataclasses.asdict(req), headers={"Authorization": f"Bearer {token}"})`.

### Resumo Técnico

O `@dataclass` do Python é mais ergonômico que a struct Go para esse caso: `dataclasses.asdict(req)` serializa automaticamente para dict sem precisar de `json.Marshal`. A mutation string é idêntica à versão Go — o protocolo GraphQL over HTTP é o mesmo independente da linguagem.

Para um cliente GraphQL real em Python, as opções são `gql` (com geração de tipos) ou `strawberry-graphql` (para expor, não consumir). O projeto usa strings cruas propositalmente, assim como o Go, para manter a mutation 100% legível e auditável sem arquivos gerados.

O Python tem uma vantagem aqui: `httpx` (cliente HTTP assíncrono/síncrono) é mais ergonômico que o `net/http` do Go para fazer POST com JSON. `httpx.post(url, json=payload)` serializa e envia em uma linha, sem `json.Marshal` + `bytes.NewBuffer` + `http.NewRequest`.

| Aspecto | Python (`httpx`) | Go (`net/http`) | Spring Boot (`WebClient`) |
|---|---|---|---|
| POST JSON em uma linha | `httpx.post(url, json=d)` | Não (3-4 linhas) | `webClient.post()...` (fluent API) |
| Serialização automática | `dataclasses.asdict()` | `json.Marshal()` | Jackson automático |
| Cliente tipado/gerado | `gql` | `genqlient` | Apollo Kotlin / DGS |
| Mutation como constante | String Python | String Go | String Java |

### Resumo Sintético

> A mutation GraphQL é a mesma string nos três projetos — o protocolo é agnóstico de linguagem. A diferença está no cliente HTTP: o `httpx` do Python é mais conveniente que o `net/http` do Go para fazer o POST. No Spring, o `WebClient` tem uma API fluente verbosa mas poderosa para lidar com erros e retries.

---

## 7. Idempotência

### O que foi feito

Arquivo: `app/services/webhook.py`

Mesma estratégia dupla do Go: verificação prévia + constraint `UNIQUE(event_id)` como barreira final.

```python
row = self.conn.execute(
    "SELECT COUNT(*) AS cnt FROM webhook_events WHERE event_id = ?",
    (req.event_id,),
).fetchone()
if row["cnt"] > 0:
    raise DuplicateEventError("evento já processado")

# ... dentro do bloco try/commit ...
self.conn.execute(
    "INSERT INTO webhook_events (event_id, card_id) VALUES (?, ?)",
    (req.event_id, req.card_id),
)
self.conn.commit()
```

### Resumo Técnico

A lógica é idêntica ao Go. A diferença está em como o erro é surfaceado: Python usa `raise DuplicateEventError`, Go usa `return ErrDuplicateEvent`. O router Python captura com `except DuplicateEventError` e converte em `HTTPException(409)`. O Go usa `errors.Is(err, service.ErrDuplicateEvent)`.

A constraint `UNIQUE` no banco é a barreira real contra race conditions — em ambas as versões. Se duas requests chegarem simultaneamente com o mesmo `event_id`, o `COUNT(*)` pode deixar as duas passarem, mas o `INSERT` da segunda vai falhar com `sqlite3.IntegrityError` (Python) ou `SQLITE_CONSTRAINT` (Go). Em ambos os casos, o `rollback` é chamado e o erro é retornado.

Em Spring Boot, o padrão equivalente seria capturar `DataIntegrityViolationException` ao invés de fazer o `COUNT(*)` prévio — mais atômico, mas menos legível. A abordagem com `COUNT(*)` primeiro é mais explícita sobre a intenção.

| Aspecto | Python | Go | Spring Boot |
|---|---|---|---|
| Verificação prévia | `COUNT(*) > 0 → raise` | `COUNT(*) > 0 → return err` | `COUNT(*) > 0 → throw` ou só constraint |
| Barreira final | `UNIQUE` + `IntegrityError` | `UNIQUE` + erro do driver | `UNIQUE` + `DataIntegrityViolationException` |
| Transação explícita | `commit()` / `rollback()` | `tx.Commit()` / `tx.Rollback()` | `@Transactional` |
| Rollback automático | Não (manual no `except`) | Não (`defer tx.Rollback()`) | Sim (Spring AOP) |

### Resumo Sintético

> Idêntico ao Go em lógica. A diferença é cosmética: Python usa exceções, Go usa valores de retorno. Nos dois casos, a constraint `UNIQUE` do banco é quem garante a atomicidade real — e nos dois casos, se a constraint falhar, o `rollback` é feito no código.

---

## 8. Regra de Negócio — Prioridade

### O que foi feito

```python
prioridade = (
    "prioridade_alta"
    if cliente["valor_patrimonio"] >= 200_000
    else "prioridade_normal"
)
```

Expressão ternária Python em uma linha — mais concisa que o `if/else` do Go, equivalente ao ternário Java.

### Resumo Técnico

Python usa `float` (IEEE 754 de 64 bits) para `valor_patrimonio`, igual ao `float64` do Go. Para valores monetários em produção, o correto seria `decimal.Decimal` do Python ou `int` em centavos — o `Decimal` é análogo ao `BigDecimal` do Java e garante aritmética exata.

O sublinhado em `200_000` é válido em Python (desde 3.6), Go (desde 1.13) e Java (desde 7) — os três suportam separadores visuais em literais numéricos.

O operador ternário `x if cond else y` do Python é equivalente ao `cond ? x : y` do Java e ao `if/else` inline do Go (que não tem ternário). Nesse caso específico, o Python é mais conciso.

| Aspecto | Python | Go | Java |
|---|---|---|---|
| Tipo padrão para dinheiro | `float` (correto: `Decimal`) | `float64` (correto: `int` centavos) | `double` (correto: `BigDecimal`) |
| Operador ternário | `x if c else y` | Não tem (usa if/else) | `c ? x : y` |
| Literais com underscore | `200_000` (Python 3.6+) | `200_000` (Go 1.13+) | `200_000` (Java 7+) |

### Resumo Sintético

> A regra de prioridade é trivial nos três. O Python tem o ternário mais legível que o Go (que não tem ternário). O aviso importante para produção vale para todos: não use `float`/`double` para dinheiro — use `Decimal` no Python, `BigDecimal` no Java, ou inteiro em centavos nos três.

---

## 9. Roteamento HTTP e DI

### O que foi feito

Arquivos: `app/routers/cliente.py`, `app/routers/webhook.py`

```python
@router.post("/clientes", status_code=201)
def create_cliente(
    req: CreateClienteRequest,
    conn: sqlite3.Connection = Depends(get_db),
):
    return ClienteService(conn).create(req)
```

O FastAPI injeta `req` (parsed do body) e `conn` (do `get_db`) automaticamente. O router retorna um `dict` — FastAPI serializa para JSON.

### Resumo Técnico

O sistema de DI do FastAPI (`Depends`) é lazy e por-request: `get_db()` só é chamado quando uma request chega, e o cleanup (`conn.close()`) roda após a response ser enviada. Isso é o padrão Request Scope, equivalente ao `@RequestScope` do Spring, mas sem annotation — é o comportamento natural de um generator.

A declaração `conn: sqlite3.Connection = Depends(get_db)` é **explícita** sobre o que o endpoint precisa — vantagem sobre o Spring onde a injeção é invisível no código do controller. E é **automática** no sentido de que o framework resolve — vantagem sobre o Go onde o `main.go` monta tudo na mão.

O override de dependência nos testes (`app.dependency_overrides[get_db] = lambda: conn_teste`) é um mecanismo de primeiro nível no FastAPI — sem necessidade de `@MockBean` ou perfis de Spring. É a feature mais elegante do FastAPI para testing.

| Aspecto | Python (FastAPI) | Go (stdlib) | Spring Boot (MVC) |
|---|---|---|---|
| Declaração de rota | `@router.post("/path")` | `mux.HandleFunc("POST /path", h)` | `@PostMapping("/path")` |
| DI no handler | `Depends(get_db)` | Parâmetro explícito da struct | `@Autowired` (implícito) |
| Override em testes | `dependency_overrides[fn]` | Passa conexão diretamente | `@MockBean` |
| Serialização da resposta | Automática (dict → JSON) | `json.NewEncoder(w).Encode(v)` | Jackson automático |
| Validação do body | Pydantic (automático) | Manual ou binding | `@Valid` + BindingResult |
| Documentação automática | Swagger + ReDoc grátis | Não | Springdoc (dependência extra) |

### Resumo Sintético

> O `Depends()` do FastAPI é o melhor dos dois mundos: explícito como o Go (você vê o que o endpoint precisa), mas automático como o Spring (o framework resolve). A killer feature é o `dependency_overrides` nos testes — trocar a conexão real pela de teste é uma linha, sem mocks nem perfis de configuração.

---

## 10. Testes Automatizados

### O que foi feito

Arquivo: `tests/test_services.py` — 10 testes com pytest.

Dois níveis de teste:

**Nível de serviço** (banco real em memória):
```python
def test_webhook_evento_duplicado(cliente_svc, webhook_svc):
    _make_cliente(cliente_svc)
    req = WebhookRequest(event_id="evt_dup", ...)
    webhook_svc.process_card_updated(req)
    with pytest.raises(DuplicateEventError):
        webhook_svc.process_card_updated(req)
```

**Nível HTTP** (stack completo via `TestClient`):
```python
def test_webhook_via_http_evento_duplicado(http_client, cliente_svc):
    _make_cliente(cliente_svc)
    payload = {...}
    assert http_client.post("/webhooks/...", json=payload).status_code == 200
    assert http_client.post("/webhooks/...", json=payload).status_code == 409
```

### Resumo Técnico

O pytest tem uma arquitetura de fixtures superior ao JUnit: fixtures são compostas por nome (parâmetro da função de teste), têm escopo configurável (`function`, `module`, `session`) e o teardown é automático via `yield`. A fixture `conn` tem escopo de função — cada teste recebe um banco limpo. As fixtures `cliente_svc` e `webhook_svc` dependem de `conn`, então compartilham a mesma conexão dentro do mesmo teste.

O `TestClient` do FastAPI/Starlette usa o `httpx` internamente e faz requests síncronas ao ASGI app sem precisar de servidor rodando. O override `app.dependency_overrides[get_db] = override_db` substitui a dependência real pela de teste — mais limpo que `@SpringBootTest` + `@MockBean` do Spring, e mais integrado que o Go (que testou apenas a camada de serviço, sem testes HTTP nativos).

Tempo de execução: **0.09s** para 10 testes (Python) vs **0.017s** para 8 testes (Go). Python é ~5x mais lento, mas ambos são ordens de magnitude mais rápidos que `@SpringBootTest` (que precisa inicializar o contexto Spring: 5-30 segundos).

| Aspecto | Python (pytest) | Go (`testing`) | Spring Boot (JUnit 5) |
|---|---|---|---|
| Framework | pytest (externo) | `testing` (stdlib) | JUnit 5 (externo) |
| Fixtures | `@pytest.fixture` + yield | `t.Helper()` + `t.Cleanup()` | `@BeforeEach`, `@AfterEach` |
| Banco em memória | `sqlite3.connect(":memory:")` | `database.New(":memory:")` | H2 em memória (`@DataJpaTest`) |
| Tests HTTP | `TestClient` (sem servidor) | `httptest.NewRecorder` | `MockMvc` / `TestRestTemplate` |
| Override de DI | `dependency_overrides` | Passa conn direto | `@MockBean` |
| Tempo (10 testes) | 0.09s | 0.017s | 5-30s (boot do contexto) |
| Paralelismo | `pytest-xdist` | `t.Parallel()` nativo | `@Execution(CONCURRENT)` |

### Resumo Sintético

> pytest com fixtures é o sistema de testes mais expressivo dos três. A composição por nome (`def test_foo(cliente_svc, webhook_svc)`) é mais legível que o setup/teardown do JUnit. O Go é mais rápido e usa a stdlib, mas o pytest tem mais poder. O Spring Boot perde feio no tempo de execução — 30 segundos de boot para rodar um teste de 10ms é o principal motivo para times migrarem para ferramentas mais leves.

---

## 11. Dependências e Build

### O que foi feito

`requirements.txt` com 5 dependências:

```
fastapi>=0.115.0
uvicorn[standard]>=0.30.0
pydantic[email]>=2.0.0
pytest>=8.0.0
httpx>=0.27.0
```

Instalação: `pip install -r requirements.txt`. Deploy: `uvicorn app.main:app`.

### Resumo Técnico

Python não compila para binário — o deploy é o código fonte + interpretador Python instalado no servidor. Para containerização, a imagem base mínima é `python:3.12-slim` (~50MB), resultando em imagens de ~150MB (Python + dependências). Maior que o Go (~10MB), menor que o Spring Boot (~350MB).

O `uvicorn` é o servidor ASGI de produção — baseado em `uvloop` (reimplementação do event loop do Python em Cython, ~2x mais rápido que o asyncio padrão). Para produção com múltiplos workers: `uvicorn --workers 4` ou `gunicorn -k uvicorn.workers.UvicornWorker`.

O `pip` não tem lock file nativo — para reproducibilidade de builds, o correto é usar `pip freeze > requirements-lock.txt` ou ferramentas como `Poetry` / `uv`. O `Poetry` também gerencia ambientes virtuais automaticamente, equivalente ao `go.sum` do Go para garantir versões exatas.

| Aspecto | Python | Go | Spring Boot |
|---|---|---|---|
| Artefato de deploy | Código fonte + venv | Binário estático único | Fat JAR (~50MB) + JVM |
| Runtime necessário | Python 3.10+ (~30MB) | Nenhum | JVM (~200MB) |
| Imagem Docker mínima | `python:3.12-slim` (~150MB) | `FROM scratch` (~10MB) | `eclipse-temurin` (~350MB) |
| Tempo de startup | ~300ms (uvicorn) | < 10ms | 2–8s |
| Gerenciador de deps | pip / Poetry / uv | go mod (nativo) | Maven / Gradle |
| Lock file nativo | Não (requer Poetry/uv) | Sim (`go.sum`) | Sim (`pom.xml` / `build.gradle`) |
| Número de deps diretas | 5 | 1 | 10–20 (starters) |

### Resumo Sintético

> Go ganha no deploy — binário único, startup instantâneo, imagem de 10MB. Python fica no meio: mais leve que o Spring, mas precisa do interpretador instalado e tem startup de ~300ms. Para Lambda com cold start, o Spring Boot é o pior dos três. Para desenvolvimento e prototipagem, o Python é o mais rápido de configurar.

---

## 12. Tabela Comparativa — As Três Linguagens

| Critério | Python (FastAPI) | Go | Java (Spring Boot) | Melhor |
|---|---|---|---|---|
| **Tempo de startup** | ~300ms | < 10ms | 2–8s | Go |
| **Memória em idle** | ~50MB | ~10MB | ~150–300MB | Go |
| **Imagem Docker** | ~150MB | ~10MB | ~350MB | Go |
| **Concorrência** | AsyncIO / threads | Goroutines (nativo) | Threads / WebFlux | Go |
| **Validação** | Pydantic (automático) | Manual (código) | `@Valid` (annotation) | Python |
| **Documentação de API** | Swagger automático | Requer lib extra | Springdoc (extra) | Python |
| **Boilerplate** | Baixo | Médio | Alto | Python |
| **Produtividade inicial** | Muito alta | Boa | Alta | Python |
| **Ecossistema / libs** | Enorme (PyPI) | Bom (crescendo) | Enorme (Maven) | Empate Python/Java |
| **Testes (velocidade)** | 0.09s (pytest) | 0.017s (stdlib) | 5–30s (boot) | Go |
| **Testes (ergonomia)** | pytest (fixtures) | `testing` (simples) | JUnit + Mockito | Python |
| **Type safety** | Parcial (runtime) | Total (compile time) | Total (compile time) | Go/Java |
| **Bugs em runtime** | Mais propenso | Menos | Menos | Go/Java |
| **Deploy (artefato)** | Código + venv | Binário único | JAR + JVM | Go |
| **Lock file / reproducibilidade** | Requer Poetry/uv | `go.sum` nativo | Maven/Gradle nativo | Go/Java |
| **Curva de aprendizado** | Baixa | Baixa-média | Alta | Python |
| **Maturidade enterprise** | Média | Crescendo | Muito alta | Java |

---

### Quando escolher cada um

**Python (FastAPI)** é a melhor escolha quando:
- Velocidade de entrega é prioridade (protótipos, MVPs, times pequenos).
- O time já conhece Python (dados, ML, scripts).
- A API precisa de documentação interativa automática (Swagger grátis).
- Há integração com pipelines de dados ou IA (ecossistema Python é imbatível nisso).
- O serviço não tem requisitos extremos de throughput ou latência.

**Go** é a melhor escolha quando:
- Performance e custo de infraestrutura são críticos.
- O serviço precisa de startup rápido (Lambda, containers com scale-to-zero).
- O time valoriza explicitidade e quer ver o fluxo completo no código.
- O sistema precisa lidar com alta concorrência sem configuração de thread pool.

**Java (Spring Boot)** é a melhor escolha quando:
- O domínio é complexo (transações distribuídas, integrações enterprise, regras de negócio elaboradas).
- O time já é Java e o ecossistema Spring é familiar.
- Há requisitos de segurança, auditoria e compliance onde o ecossistema Spring Security brilha.
- A organização tem padrões estabelecidos em torno de Maven/Gradle e CI/CD Java.

---

### Síntese para apresentação

> Para esse projeto específico — um microsserviço de integração com o Pipefy, com duas rotas, regras simples e SQLite — o **Python com FastAPI** é a escolha mais produtiva: menos código, validação automática, Swagger grátis. O **Go** seria a escolha certa se fosse um serviço de alta escala em produção. O **Spring Boot** seria escolhido se o time fosse Java e o projeto tivesse muito mais complexidade de domínio.
