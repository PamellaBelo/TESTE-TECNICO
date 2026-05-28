
from dataclasses import dataclass, field
from typing import Any

CREATE_CARD_MUTATION = """
mutation CreateCard($input: CreateCardInput!) {
  createCard(input: $input) {
    card {
      id
      title
    }
  }
}"""

UPDATE_CARD_FIELD_MUTATION = """
mutation UpdateCardField($input: UpdateCardFieldInput!) {
  updateCardField(input: $input) {
    card {
      id
    }
    success
  }
}"""


@dataclass
class GraphQLRequest:
    query: str
    variables: dict[str, Any] = field(default_factory=dict)


def build_create_card_request(
    pipe_id: str,
    nome: str,
    email: str,
    tipo_solicitacao: str,
    valor_patrimonio: float,
) -> GraphQLRequest:
    return GraphQLRequest(
        query=CREATE_CARD_MUTATION,
        variables={
            "input": {
                "pipe_id": pipe_id,
                "title": nome,
                "fields_attributes": [
                    {"field_id": "email", "field_value": email},
                    {"field_id": "tipo_solicitacao", "field_value": tipo_solicitacao},
                    {"field_id": "valor_patrimonio", "field_value": f"{valor_patrimonio:.2f}"},
                ],
            }
        },
    )


def build_update_card_field_request(
    card_id: str, field_id: str, new_value: str
) -> GraphQLRequest:
    return GraphQLRequest(
        query=UPDATE_CARD_FIELD_MUTATION,
        variables={
            "input": {
                "card_id": card_id,
                "field_id": field_id,
                "new_value": new_value,
            }
        },
    )
