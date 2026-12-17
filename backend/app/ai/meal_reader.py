"""Read meals with AI: rewrite typed text into plain items (Groq, or Gemini as a fallback), or name the foods in a
meal photo (Gemini). Smarty's own parser then matches each item to its catalog.

The model only names foods ("do plate chhole bhature" -> "2 plate chole", "2 piece bhatura"). Foods still come
from the catalog and grams from the portion rules, so the model can't invent nutrients. Only the meal text or
photo is sent: no account details. eval/AI_READER_PROTOCOL.md evaluates the Groq text reader; the Gemini text
fallback and the photo reader have not been evaluated.
"""

from __future__ import annotations

import base64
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


PHOTO_PROMPT = """You look at a photo of a meal and list the foods and drinks in it.

For each one, give:
- quantity: how many of the unit you can see; estimate portions from plates, bowls and hands in the photo
- unit: one of g, ml, piece, katori, bowl, plate, glass, cup, slice, tbsp, tsp, serving, or "" if none fits
- food: the dish's common name in English letters. Name Indian dishes the way an Indian menu writes them, with a
  short English description in brackets when the name alone may be unclear, e.g. "rajma (kidney bean curry)";
  name other dishes by their everyday English name, e.g. "fried egg", "spaghetti bolognese"

Rules: list only foods you can see. Split a thali or a combination plate into separate items. Never give
calories or nutrients. If the photo doesn't show food, return an empty list."""

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
PHOTO_TIMEOUT_SECONDS = 20.0
# Gemini's response schema is an OpenAPI subset: the same shape as SCHEMA without additionalProperties, and
# enum values can't be empty, so "no unit" is "none" there (_clean turns it back into "").
GEMINI_UNITS = [u for u in UNITS if u] + ["none"]
GEMINI_UNIT_NOTE = '\n\nWhere these rules say the unit is "", give "none" instead.'
GEMINI_SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "quantity": {"type": "number"},
                    "unit": {"type": "string", "enum": GEMINI_UNITS},
                    "food": {"type": "string"},
                },
                "required": ["quantity", "unit", "food"],
            },
        }
    },
    "required": ["items"],
}


def is_configured(allow_gemini: bool = True) -> bool:
    """Typed meals can be read by Groq, or by Gemini when only that key is set and Gemini is allowed."""
    settings = get_settings()
    return bool(settings.groq_api_key or (settings.gemini_api_key and allow_gemini))


def photo_configured(allow_gemini: bool = True) -> bool:
    return bool(get_settings().gemini_api_key) and allow_gemini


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


def _post_gemini(payload: dict, api_key: str, model: str, timeout: float) -> dict:
    request = urllib.request.Request(
        GEMINI_URL.format(model=model),
        data=json.dumps(payload).encode(),
        headers={"x-goog-api-key": api_key, "Content-Type": "application/json", "User-Agent": "smarty-meal-reader/1"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read())


def _clean(raw: object) -> list[RewrittenItem]:
    """Keep only well-formed items: a known unit, a short name, a sane quantity."""
    items: list[RewrittenItem] = []
    for entry in raw[:MAX_ITEMS] if isinstance(raw, list) else []:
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


def _error_reason(err: urllib.error.HTTPError) -> str:
    """The provider's short error message (Groq and Gemini both answer {"error": {"message": ...}}), so a fault
    such as a retired model shows in the log. Neither echoes the API key."""
    try:
        body = json.loads(err.read(4000) or b"{}")
        error = body.get("error", {}) if isinstance(body, dict) else {}
        reason = error.get("message", "") if isinstance(error, dict) else str(error)
    except (OSError, ValueError, AttributeError):
        return "no details"
    return " ".join(str(reason).split())[:300] or "no details"


def _call(name: str, send) -> list:
    """Run one AI request; turn every kind of failure into AIUnavailable with a message users can read."""
    t0 = time.perf_counter()
    try:
        return send()
    except urllib.error.HTTPError as err:
        logger.warning("%s returned HTTP %s: %s", name, err.code, _error_reason(err))
        if err.code == 429:
            raise AIUnavailable("The AI service is busy right now. Please try again later.") from None
        raise AIUnavailable("The AI service couldn't read that meal. Please try again later.") from None
    except (urllib.error.URLError, TimeoutError, OSError):
        logger.warning("%s request failed or timed out", name)
        raise AIUnavailable("The AI service didn't answer in time. Please try again.") from None
    except (KeyError, IndexError, TypeError, ValueError):
        logger.warning("%s answer didn't match the schema", name)
        raise AIUnavailable("The AI service gave an answer Smarty couldn't use.") from None
    finally:
        logger.info("%s meal read took %.0f ms", name, (time.perf_counter() - t0) * 1000.0)


def _groq_items(text: str) -> list:
    settings = get_settings()
    payload = {
        "model": settings.groq_model,
        "temperature": 0,
        "messages": [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": text}],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "meal_items", "strict": True, "schema": SCHEMA},
        },
    }
    body = _post(payload, settings.groq_api_key)
    return json.loads(body["choices"][0]["message"]["content"])["items"]


def _gemini_items(prompt: str, parts: list[dict], timeout: float) -> list:
    settings = get_settings()
    payload = {
        "systemInstruction": {"parts": [{"text": prompt + GEMINI_UNIT_NOTE}]},
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {
            "temperature": 0,
            "responseMimeType": "application/json",
            "responseSchema": GEMINI_SCHEMA,
        },
    }
    body = _post_gemini(payload, settings.gemini_api_key, settings.gemini_model, timeout)
    # Thinking models may add "thought" parts before the answer; only the answer is JSON.
    answer = "".join(p.get("text", "") for p in body["candidates"][0]["content"]["parts"] if not p.get("thought"))
    return json.loads(answer)["items"]


def rewrite(text: str, allow_gemini: bool = True) -> list[RewrittenItem]:
    """Ask Groq for the item list, or Gemini when Groq isn't set up or fails (and Gemini is allowed where the
    user is: see app/ai/region.py). Raises AIUnavailable when neither answers; never returns made-up items."""
    settings = get_settings()
    use_gemini = bool(settings.gemini_api_key) and allow_gemini
    if not (settings.groq_api_key or use_gemini):
        raise AIUnavailable("AI reading isn't available here.")
    if settings.groq_api_key:
        try:
            return _clean(_call("Groq", lambda: _groq_items(text)))
        except AIUnavailable:
            if not use_gemini:
                raise
            logger.info("Groq failed; reading the meal with Gemini instead")
    return _clean(_call("Gemini", lambda: _gemini_items(SYSTEM_PROMPT, [{"text": text}], TIMEOUT_SECONDS)))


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


def _to_parsed(items: list[RewrittenItem], catalog: Catalog, note: str) -> list[ParsedItem]:
    parsed: list[ParsedItem] = []
    for item in items:
        for p in _best_parse(item, catalog):
            p.notes.insert(0, note.format(item=item.as_text()))
            if p.confidence == "high":
                p.confidence = "medium"
            parsed.append(p)
    return parsed


def read_meal(text: str, catalog: Catalog, allow_gemini: bool = True) -> list[ParsedItem]:
    """The AI rewrite, then Smarty's parser on each item; every item notes that the AI read it."""
    return _to_parsed(rewrite(text, allow_gemini), catalog, 'AI read this as "{item}". Check it before saving.')


def read_photo(image: bytes, mime_type: str, catalog: Catalog) -> list[ParsedItem]:
    """Gemini names the foods in a meal photo; Smarty's parser and catalog give grams and nutrients, as for
    typed meals. Only the image is sent: no account details, and the photo isn't stored."""
    if not photo_configured():
        raise AIUnavailable("Photo reading isn't set up on this server.")
    parts = [
        {"text": "List the foods in this meal photo."},
        {"inline_data": {"mime_type": mime_type, "data": base64.b64encode(image).decode()}},
    ]
    items = _clean(_call("Gemini photo", lambda: _gemini_items(PHOTO_PROMPT, parts, PHOTO_TIMEOUT_SECONDS)))
    return _to_parsed(items, catalog, 'From your photo: "{item}". Portions from a photo are rough, so check them.')
