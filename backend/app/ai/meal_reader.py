"""Rewrite a meal the parser couldn't read into plain items, using Groq, then parse those with Smarty's own rules.

The model only rewrites text ("do plate chhole bhature" -> "2 plate chole", "2 piece bhatura"). Foods still come
from the catalog and grams from the portion rules, so the model can't invent nutrients. Only the meal text is
sent: no account details. See eval/AI_READER_PROTOCOL.md for how it is evaluated.
"""

from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

from app.config import get_settings
from app.nutrition.catalog import Catalog
from app.nutrition.parser import ParsedItem, parse_meal

logger = logging.getLogger("smarty")

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
TIMEOUT_SECONDS = 8.0
MAX_ITEMS = 12
UNITS = ["", "g", "ml", "piece", "katori", "bowl", "plate", "glass", "cup", "slice", "tbsp", "tsp", "serving"]

SYSTEM_PROMPT = """You turn a meal description typed by someone in India into a list of food items.
The text may be English, Hindi, Hinglish or another Indian language, in any script, with spelling mistakes.

For each food or drink the person ate, give:
- quantity: the number they said; use 1 if they gave none, 0.5 for "half" or "thoda"
- unit: one of g, ml, piece, katori, bowl, plate, glass, cup, slice, tbsp, tsp, serving, or "" if none fits
- food: the dish's common name in English letters, the way an Indian menu writes it, with a short English
  description in brackets when the name alone may be unclear, e.g. "rajma (kidney bean curry)", "roti",
  "chole (chickpea curry)", "doodh (milk)"

Rules: list only foods that were mentioned. Split combinations such as "rajma chawal" into separate items. Never
give calories or nutrients. If the text isn't about food, return an empty list."""

SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "quantity": {"type": "number"},
                    "unit": {"type": "string", "enum": UNITS},
                    "food": {"type": "string"},
                },
                "required": ["quantity", "unit", "food"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["items"],
    "additionalProperties": False,
}


class AIUnavailable(Exception):
    """The AI service isn't set up, or didn't answer usefully. The message is safe to show to users."""


@dataclass(frozen=True)
class RewrittenItem:
    quantity: float
    unit: str
    food: str

    def as_text(self, food: str | None = None) -> str:
        unit = f" {self.unit}" if self.unit else ""
        return f"{self.quantity:g}{unit} {food or self.food}"

    def name_variants(self) -> list[str]:
        """ "moong dal (yellow lentil curry)" -> the full text, "moong dal", then "yellow lentil curry"."""
        name, _, rest = self.food.partition("(")
        variants = [self.food, name.strip(), rest.rstrip(")").strip()]
        return [v for i, v in enumerate(variants) if v and v not in variants[:i]]


def is_configured() -> bool:
    return bool(get_settings().groq_api_key)


def _post(payload: dict, api_key: str) -> dict:
    request = urllib.request.Request(
        GROQ_URL,
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "smarty-meal-reader/1",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return json.loads(response.read())


def rewrite(text: str) -> list[RewrittenItem]:
    """Ask Groq for the item list. Raises AIUnavailable on any failure; never returns made-up items."""
    settings = get_settings()
    if not settings.groq_api_key:
        raise AIUnavailable("AI reading isn't set up on this server.")
    payload = {
        "model": settings.groq_model,
        "temperature": 0,
        "messages": [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": text}],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "meal_items", "strict": True, "schema": SCHEMA},
        },
    }
    t0 = time.perf_counter()
    try:
        body = _post(payload, settings.groq_api_key)
        content = json.loads(body["choices"][0]["message"]["content"])
        raw = content["items"]
    except urllib.error.HTTPError as err:
        logger.warning("Groq returned HTTP %s", err.code)
        if err.code == 429:
            raise AIUnavailable("The AI service is busy right now. Please try again later.") from None
        raise AIUnavailable("The AI service couldn't read that meal. Please try again later.") from None
    except (urllib.error.URLError, TimeoutError, OSError):
        logger.warning("Groq request failed or timed out")
        raise AIUnavailable("The AI service didn't answer in time. Please try again.") from None
    except (KeyError, IndexError, TypeError, ValueError):
        logger.warning("Groq answer didn't match the schema")
        raise AIUnavailable("The AI service gave an answer Smarty couldn't use.") from None
    finally:
        logger.info("Groq meal rewrite took %.0f ms", (time.perf_counter() - t0) * 1000.0)

    items: list[RewrittenItem] = []
    for entry in raw[:MAX_ITEMS]:
        try:
            quantity = float(entry["quantity"])
            unit = str(entry["unit"]).strip().lower()
            food = " ".join(str(entry["food"]).split())[:80]
        except (KeyError, TypeError, ValueError):
            continue
        if not food or not 0 < quantity <= 50:
            continue
        items.append(RewrittenItem(quantity, unit if unit in UNITS else "", food))
    return items


def _best_parse(item: RewrittenItem, catalog: Catalog) -> list[ParsedItem]:
    """Parse each way of naming the food and keep the one whose foods the catalog matches best."""
    best: list[ParsedItem] = []
    best_key = (-1, -1.0)
    for name in item.name_variants():
        parsed = parse_meal(item.as_text(name), catalog)
        found = [p for p in parsed if p.food]
        key = (len(found), sum(p.match_score for p in found) / max(1, len(found)))
        if key > best_key:
            best, best_key = parsed, key
    return best


def read_meal(text: str, catalog: Catalog) -> list[ParsedItem]:
    """The AI rewrite, then Smarty's parser on each item; every item notes that the AI read it."""
    parsed: list[ParsedItem] = []
    for item in rewrite(text):
        for p in _best_parse(item, catalog):
            p.notes.insert(0, f'AI read this as "{item.as_text()}". Check it before saving.')
            if p.confidence == "high":
                p.confidence = "medium"
            parsed.append(p)
    return parsed
