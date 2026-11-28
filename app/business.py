"""Business profile: policies, categories and routing rules, loaded from JSON."""

import json
import unicodedata
from dataclasses import dataclass
from pathlib import Path

# Which team handles each category. Kept in code so routing never depends on the model.
TEAM_BY_CATEGORY = {
    "order_status": "logística",
    "return_refund": "postventa",
    "product_question": "atención al cliente",
    "sales_lead": "ventas",
    "complaint": "postventa",
    "other": "atención al cliente",
}


def normalize(text: str) -> str:
    """Lowercase and strip accents so 'devolución' matches 'devolucion'."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


@dataclass(frozen=True)
class Business:
    name: str
    description: str
    signature: str
    policies: dict[str, str]
    categories: dict[str, str]

    @classmethod
    def from_file(cls, path: Path) -> "Business":
        raw = json.loads(path.read_text(encoding="utf-8"))
        missing = set(TEAM_BY_CATEGORY) - set(raw["categories"])
        if missing:
            raise ValueError(f"business.json is missing categories: {sorted(missing)}")
        return cls(
            name=raw["name"],
            description=raw["description"],
            signature=raw["support_signature"],
            policies=raw["policies"],
            categories=raw["categories"],
        )
