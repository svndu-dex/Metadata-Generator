"""
Gemini Vision API client.
Handles metadata generation and image quality scoring.
"""
from __future__ import annotations

import base64
import io
import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Optional

import google.generativeai as genai
from PIL import Image

PREFERRED_GEMINI_MODELS = [
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.5-pro",
    "gemini-2.0-flash",
    "gemini-1.5-flash",
    "gemini-1.5-pro",
]

MIME_MAP: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".tiff": "image/tiff",
    ".webp": "image/webp",
}

# ---------------------------------------------------------------------------
# Model wrapper — avoids mutating the genai.GenerativeModel object
# ---------------------------------------------------------------------------

@dataclass
class GeminiClient:
    """Thin wrapper that keeps track of the resolved model name separately."""
    model: genai.GenerativeModel
    model_name: str

    def generate_content(self, contents):
        return self.model.generate_content(contents)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _configure_api(api_key: str) -> None:
    """Configure the Gemini SDK once. Safe to call multiple times."""
    genai.configure(api_key=api_key)


@lru_cache(maxsize=4)
def _cached_model_list(api_key: str) -> list[str]:
    """
    Fetch and cache the list of available generateContent-capable models.
    Cached per API key so repeated calls don't hit the network.
    """
    _configure_api(api_key)
    available: list[str] = []
    for m in genai.list_models():
        methods = getattr(m, "supported_generation_methods", []) or []
        if "generateContent" not in methods:
            continue
        name = getattr(m, "name", "")
        if name.startswith("models/"):
            name = name.split("/", 1)[1]
        if name:
            available.append(name)
    return available


def _extract_json(text: str) -> str:
    """
    Robustly extract a JSON object from a model response.
    Handles:
      - Bare JSON
      - ```json ... ``` fences anywhere in the text
      - Leading/trailing prose before or after the JSON block
    """
    # 1. Try to find a fenced block first
    fence_match = re.search(r"```(?:json)?\s*(\{.*?})\s*```", text, re.DOTALL)
    if fence_match:
        return fence_match.group(1).strip()

    # 2. Find the outermost { ... } in the raw text
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1].strip()

    return text.strip()


def _encode_image(image_path: str) -> dict:
    """
    Encode an image file as a Gemini inline data part (JPEG, max 1024 px).
    Resizing and JPEG re-encoding are done once; result is a plain dict
    compatible with the generative AI SDK.
    """
    path = Path(image_path)
    img = Image.open(path)
    img.thumbnail((1024, 1024), Image.LANCZOS)
    if img.mode in ("RGBA", "P"):
        img = img.convert("RGB")

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    b64 = base64.b64encode(buf.getvalue()).decode()

    return {"inline_data": {"mime_type": "image/jpeg", "data": b64}}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def list_generate_models(api_key: str) -> list[str]:
    """Return all models that support generateContent for the given key."""
    return _cached_model_list(api_key)


def resolve_model_name(api_key: str, requested_model: str = "auto") -> str:
    """
    Pick the best available model.
    - If ``requested_model`` is a known available model, use it.
    - Otherwise walk PREFERRED_GEMINI_MODELS and return the first match.
    - Final fallback: whatever the API returns first.
    """
    available = list_generate_models(api_key)
    requested = (requested_model or "auto").strip()

    if requested and requested != "auto":
        if requested in available:
            return requested
        # Requested model not found — log a warning and fall through
        import warnings
        warnings.warn(
            f"Requested Gemini model '{requested}' is not available. "
            f"Falling back to preferred list. Available: {available}",
            stacklevel=2,
        )

    for preferred in PREFERRED_GEMINI_MODELS:
        if preferred in available:
            return preferred

    if available:
        return available[0]

    raise RuntimeError(
        "No Gemini models with generateContent support are available for this API key."
    )


def configure(api_key: str, model_name: str = "auto") -> GeminiClient:
    """
    Build and return a :class:`GeminiClient`.

    Unlike the original, this does NOT mutate the model object — the resolved
    name is stored on the wrapper instead, which is safe and inspectable.
    """
    if not api_key or not api_key.strip():
        raise ValueError("Gemini API key must not be empty.")

    _configure_api(api_key)
    resolved = resolve_model_name(api_key, model_name)
    model = genai.GenerativeModel(resolved)
    return GeminiClient(model=model, model_name=resolved)


def generate_metadata(
    client: GeminiClient,
    image_path: str,
    keyword_count: int = 50,
    *,
    _image_part: Optional[dict] = None,  # pre-encoded part, avoids re-encoding
) -> dict:
    """
    Generate microstock metadata for an image via Gemini Vision.

    Returns::

        {
            "title":       str,   # ≤200 chars
            "description": str,   # ≤100 chars
            "keywords":    list[str],
            "category":    str,
            "error":       str | None,
        }
    """
    prompt = f"""You are an expert microstock photographer and SEO specialist.
Analyze this image and generate optimized metadata for Adobe Stock / Shutterstock / Getty.

Return ONLY a valid JSON object with exactly these fields:
{{
  "title": "A descriptive, SEO-rich title under 200 characters. Include key subject, action, setting, mood. No brand names.",
  "description": "A concise description under 100 characters. Natural language and keyword-rich.",
  "keywords": ["list", "of", "exactly", "{keyword_count}", "lowercase", "keywords", "most", "relevant", "first"],
  "category": "Most relevant Adobe Stock category from: Animals, Buildings/Architecture, Business/Finance, Education, Food/Drink, Healthcare/Medical, Holidays, Industrial, Landscapes, Lifestyle, Nature, Objects, People, Science, Sports/Recreation, Technology, Transportation, Travel"
}}

Rules:
- Title: specific, descriptive, no generic filler like "beautiful" or "amazing"
- Title: maximum 200 characters
- Description: maximum 100 characters
- Keywords: singular forms preferred, include concepts/colors/mood/style/technique
- Exactly {keyword_count} keywords, no duplicates, lowercase
- No trademarked names, no people's real names
- Return ONLY the JSON, no explanation, no markdown"""

    try:
        img_part = _image_part or _encode_image(image_path)
        response = client.generate_content([prompt, img_part])
        data = json.loads(_extract_json(response.text))

        data["title"] = str(data.get("title", "")).strip()[:200]
        data["description"] = str(data.get("description", "")).strip()[:100]

        seen: set[str] = set()
        clean_keywords: list[str] = []
        for kw in data.get("keywords", []):
            kw = str(kw).strip().lower()
            if kw and kw not in seen:
                seen.add(kw)
                clean_keywords.append(kw)
        data["keywords"] = clean_keywords[:keyword_count]
        data["error"] = None
        return data

    except Exception as exc:
        return {
            "title": "", "description": "", "keywords": [],
            "category": "", "error": str(exc),
        }


def qualify_for_adobe(
    client: GeminiClient,
    image_path: str,
    *,
    _image_part: Optional[dict] = None,
) -> dict:
    """
    Score an image for Adobe Stock submission quality.

    Returns::

        {
            "verdict":         "pass" | "fail",
            "overall_score":   int,   # 0-100; ≥75 = pass
            "sharpness":       int,
            "noise":           int,   # lower is better
            "ai_artifact_risk":int,   # lower is better
            "anatomy_score":   int,
            "composition":     int,
            "technical_issues":list[str],
            "rejection_risks": list[str],
            "suggestions":     list[str],
            "error":           str | None,
        }
    """
    prompt = """You are a senior Adobe Stock image reviewer with 10 years of experience.
Analyze this image strictly for Adobe Stock submission quality.

Return ONLY a valid JSON object:
{
  "verdict": "pass or fail",
  "overall_score": <integer 0-100>,
  "sharpness": <integer 0-100, 100=razor sharp>,
  "noise": <integer 0-100, 0=no noise, 100=very noisy — lower is better>,
  "ai_artifact_risk": <integer 0-100, 0=no AI flaws, 100=many AI artifacts — lower is better>,
  "anatomy_score": <integer 0-100, rate how correctly human/animal anatomy is rendered, 100=perfect>,
  "composition": <integer 0-100>,
  "technical_issues": ["list of specific technical problems found, empty array if none"],
  "rejection_risks": ["specific Adobe Stock rejection reasons that apply, empty if none"],
  "suggestions": ["actionable improvement suggestions, empty if none needed"]
}

Adobe Stock rejection triggers to check for:
- Motion blur or soft focus (unless intentional and creative)
- Heavy noise / grain especially in dark areas
- AI-generated artifacts: malformed hands (wrong finger count), distorted faces,
  garbled text, unnatural skin textures, floating limbs, objects merging incorrectly
- Watermarks, logos, or recognizable brand names
- Overexposure / blown highlights with no detail
- Severe chromatic aberration
- Poor white balance giving unnatural skin tones
- Distracting dust spots or sensor artifacts
- Inappropriate or offensive content

Scoring: overall_score >= 75 = pass, < 75 = fail
Return ONLY the JSON."""

    try:
        img_part = _image_part or _encode_image(image_path)
        response = client.generate_content([prompt, img_part])
        data = json.loads(_extract_json(response.text))
        data["error"] = None
        return data

    except Exception as exc:
        return {
            "verdict": "error", "overall_score": 0,
            "sharpness": 0, "noise": 0, "ai_artifact_risk": 0,
            "anatomy_score": 0, "composition": 0,
            "technical_issues": [], "rejection_risks": [],
            "suggestions": [], "error": str(exc),
        }


def analyze_image(
    client: GeminiClient,
    image_path: str,
    keyword_count: int = 50,
) -> tuple[dict, dict]:
    """
    Run both metadata generation and Adobe quality scoring in a single
    image encode pass.  Returns ``(metadata_dict, quality_dict)``.

    Use this instead of calling :func:`generate_metadata` and
    :func:`qualify_for_adobe` separately to avoid encoding the image twice.
    """
    img_part = _encode_image(image_path)
    metadata = generate_metadata(client, image_path, keyword_count, _image_part=img_part)
    quality = qualify_for_adobe(client, image_path, _image_part=img_part)
    return metadata, quality