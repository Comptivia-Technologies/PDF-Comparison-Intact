import json
import logging
import math
import urllib.error
import urllib.request

from app.core.config import settings
from app.services.azure.credentials import get_bearer_token, uses_entra_auth

logger = logging.getLogger(__name__)

VECTORIZE_API_VERSION = "2024-02-01"
ANALYZE_API_VERSION = "2024-02-01"
ANALYZE_FALLBACK_FEATURES = "tags,objects"


def vision_configured() -> bool:
    if not settings.azure_vision_endpoint.strip():
        return False
    if uses_entra_auth():
        from app.services.azure.credentials import entra_configured

        return entra_configured()
    return bool(settings.azure_vision_key.strip())


def cosine_similarity(vector_a: list[float], vector_b: list[float]) -> float:
    if len(vector_a) != len(vector_b) or not vector_a:
        return 0.0
    dot = sum(a * b for a, b in zip(vector_a, vector_b))
    mag_a = math.sqrt(sum(a * a for a in vector_a))
    mag_b = math.sqrt(sum(b * b for b in vector_b))
    if mag_a == 0 or mag_b == 0:
        return 0.0
    return dot / (mag_a * mag_b)


def _vision_headers(content_type: str) -> dict[str, str]:
    headers = {"Content-Type": content_type}
    if uses_entra_auth():
        headers["Authorization"] = f"Bearer {get_bearer_token()}"
    else:
        headers["Ocp-Apim-Subscription-Key"] = settings.azure_vision_key.strip()
    return headers


def _read_http_error_body(exc: urllib.error.HTTPError) -> str:
    try:
        return exc.read().decode("utf-8", errors="replace")
    except OSError:
        return ""


def _post_json(url: str, body: bytes, content_type: str) -> dict:
    request = urllib.request.Request(
        url,
        data=body,
        headers=_vision_headers(content_type),
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as exc:
        detail = _read_http_error_body(exc)
        logger.warning(
            "Vision API failed: HTTP %s — %s",
            exc.code,
            detail or exc.reason,
        )
        raise


def _vectorize_url() -> str:
    endpoint = settings.azure_vision_endpoint.rstrip("/")
    model_version = settings.azure_vision_model_version.strip() or "2023-10-01"
    return (
        f"{endpoint}/computervision/retrieval:vectorizeImage"
        f"?api-version={VECTORIZE_API_VERSION}&model-version={model_version}"
    )


def _analyze_url() -> str:
    endpoint = settings.azure_vision_endpoint.rstrip("/")
    return (
        f"{endpoint}/computervision/imageanalysis:analyze"
        f"?api-version={ANALYZE_API_VERSION}&features={ANALYZE_FALLBACK_FEATURES}"
    )


def _vectorize_image(image_bytes: bytes) -> list[float]:
    payload = _post_json(_vectorize_url(), image_bytes, "application/octet-stream")
    vector = payload.get("vector")
    if not isinstance(vector, list):
        raise ValueError("Vision vectorize response missing vector")
    return vector


def _analyze_image(image_bytes: bytes) -> dict:
    return _post_json(_analyze_url(), image_bytes, "application/octet-stream")


def _tag_names(payload: dict) -> set[str]:
    tags = payload.get("tagsResult", {}) or {}
    values = tags.get("values") or []
    return {str(item.get("name", "")).lower() for item in values if item.get("name")}


def _object_names(payload: dict) -> set[str]:
    objects = payload.get("objectsResult", {}) or {}
    values = objects.get("values") or []
    names: set[str] = set()
    for item in values:
        for tag in item.get("tags") or []:
            name = tag.get("name")
            if name:
                names.add(str(name).lower())
    return names


def _visual_feature_similarity(image_a: bytes, image_b: bytes) -> float:
    ref = _analyze_image(image_a)
    inc = _analyze_image(image_b)
    ref_features = _tag_names(ref) | _object_names(ref)
    inc_features = _tag_names(inc) | _object_names(inc)
    if not ref_features and not inc_features:
        return 1.0
    union = ref_features | inc_features
    if not union:
        return 1.0
    overlap = len(ref_features & inc_features) / len(union)
    return overlap


def _embedding_similarity(image_a: bytes, image_b: bytes) -> float:
    return cosine_similarity(_vectorize_image(image_a), _vectorize_image(image_b))


def compare_image_similarity(image_a: bytes, image_b: bytes) -> float:
    mode = (settings.azure_vision_compare_mode or "auto").strip().lower()
    if mode == "analyze":
        return _visual_feature_similarity(image_a, image_b)
    if mode == "embeddings":
        return _embedding_similarity(image_a, image_b)

    try:
        return _embedding_similarity(image_a, image_b)
    except (urllib.error.HTTPError, ValueError, KeyError, json.JSONDecodeError) as exc:
        logger.info(
            "Vision embeddings unavailable (%s); falling back to analyze tags/objects",
            exc,
        )
        return _visual_feature_similarity(image_a, image_b)


def compare_image_files(path_a: str, path_b: str) -> float | None:
    if not vision_configured():
        return None
    try:
        with open(path_a, "rb") as file_a, open(path_b, "rb") as file_b:
            return compare_image_similarity(file_a.read(), file_b.read())
    except (OSError, urllib.error.URLError, ValueError, KeyError, json.JSONDecodeError) as exc:
        logger.warning("Vision similarity check failed: %s", exc)
        return None
