import json
import logging
import math
import os

from openai import OpenAI

from ideas.privacy import mask_contacts

logger = logging.getLogger(__name__)

DEFAULT_GMS_BASE_URL = "https://gms.ssafy.io/gmsapi/api.openai.com/v1"
DEFAULT_EMBEDDING_MODEL = "text-embedding-3-small"
DEFAULT_EMBEDDING_DIMENSIONS = 512


def _configured_model(key, default):
    model = os.getenv(key, "").strip() or default
    if "astra" in model.lower():
        raise ValueError(f"{key} specifies a disabled model")
    return model


DEFAULT_CHAT_MODEL = _configured_model("AI_MODEL_BASIC", "gpt-6-luna")
ANALYSIS_MODEL = _configured_model("AI_MODEL_ANALYSIS", "gpt-4o")
REPORT_MODEL = _configured_model("AI_MODEL_REPORT", "gpt-6.1-sol")


def is_valid_embedding(vector, expected_dim=DEFAULT_EMBEDDING_DIMENSIONS):
    """Return True if vector is a finite, nonzero numeric sequence of expected_dim."""
    if not isinstance(vector, (list, tuple)) or len(vector) != expected_dim:
        return False
    has_nonzero = False
    for val in vector:
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            return False
        if not math.isfinite(val):
            return False
        if val != 0:
            has_nonzero = True
    return has_nonzero


def get_text_embedding(
    text: str,
    *,
    model: str = DEFAULT_EMBEDDING_MODEL,
    dimensions: int = DEFAULT_EMBEDDING_DIMENSIONS,
    timeout: float = 10.0,
) -> list[float] | None:
    """Fetch a 512-dim text embedding from SSAFY GMS; return None on missing config or failure."""
    cleaned = (text or "").strip()
    if not cleaned:
        return None

    api_key = os.getenv("GMS_API_KEY", "").strip()
    if not api_key:
        return None

    base_url = os.getenv("GMS_BASE_URL", DEFAULT_GMS_BASE_URL).strip() or DEFAULT_GMS_BASE_URL
    try:
        client = OpenAI(api_key=api_key, base_url=base_url, timeout=timeout)
        response = client.embeddings.create(model=model, input=mask_contacts(cleaned), dimensions=dimensions)
        embedding = list(response.data[0].embedding)
        if not is_valid_embedding(embedding, expected_dim=dimensions):
            logger.warning("GMS returned an invalid embedding vector.")
            return None
        return embedding
    except Exception as exc:
        logger.warning("Failed to fetch GMS embedding; falling back to TF-IDF: %s", type(exc).__name__)
        return None


def chat_json(
    system_prompt: str,
    user_prompt: str,
    *,
    model: str = DEFAULT_CHAT_MODEL,
    max_tokens: int = 800,
    temperature: float = 0.2,
    timeout: float = 15.0,
) -> dict | None:
    """Call GMS Chat Completions in JSON mode, retrying once on invalid JSON."""
    if "astra" in model.lower():
        return None
    api_key = os.getenv("GMS_API_KEY", "").strip()
    if not api_key:
        return None

    base_url = os.getenv("GMS_BASE_URL", DEFAULT_GMS_BASE_URL).strip() or DEFAULT_GMS_BASE_URL
    try:
        client = OpenAI(api_key=api_key, base_url=base_url, timeout=timeout)
    except Exception:
        logger.warning("GMS chat client unavailable.")
        return None

    system_prompt = mask_contacts(system_prompt)
    user_prompt = mask_contacts(user_prompt)
    for attempt in range(2):
        sys_msg = system_prompt
        if attempt == 1:
            sys_msg = system_prompt + "\n반드시 유효한 단일 JSON 객체만 출력하십시오."
        if model.startswith("gpt-6"):
            # The completion budget includes reasoning tokens for Sol.
            luna = "luna" in model
            options = dict(
                reasoning_effort="none" if luna else "low",
                max_completion_tokens=max_tokens + (0 if luna else 2048),
            )
        else:
            options = dict(max_tokens=max_tokens, temperature=0.1 if attempt else temperature)
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": sys_msg},
                    {"role": "user", "content": user_prompt},
                ],
                response_format={"type": "json_object"},
                **options,
            )
            content = (response.choices[0].message.content or "").strip()
            parsed = json.loads(content)
            if isinstance(parsed, dict):
                return parsed
            logger.warning("GMS chat_json returned non-object JSON on attempt %d.", attempt + 1)
        except json.JSONDecodeError:
            logger.warning("GMS chat_json parse error on attempt %d", attempt + 1)
            continue
        except Exception as exc:
            logger.warning("GMS chat_json request failed: %s", type(exc).__name__)
            return None
    return None
