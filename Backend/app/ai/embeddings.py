"""
The one embedding model (D-006): fastembed/ONNX, loaded once per process.

The worker loads it at start and embeds resumes and jobs. The API warms it in a background thread at start
(Q7.13), so the first search or job match does not wait for it. No network after the first download.
"""
import threading
from functools import lru_cache
from typing import List, Optional, Sequence

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

MODEL = "BAAI/bge-small-en-v1.5"
DIM = 384
MAX_CHARS = 6000
_model = None
_lock = threading.Lock()


class EmbeddingUnavailable(Exception):
    """The model could not be loaded; callers report the step as degraded."""


def load():
    global _model
    if _model is None:
        with _lock:
            if _model is None:
                try:
                    from fastembed import TextEmbedding
                    _model = TextEmbedding(MODEL, cache_dir=settings.EMBEDDING_CACHE_DIR or None)
                except Exception as exc:
                    logger.error(f"Embedding model could not be loaded: {exc}")
                    raise EmbeddingUnavailable("The text-matching model is not available.") from exc
    return _model


def warm() -> bool:
    """Load the model and run it once (the first run is slow too). False when it is off or cannot load."""
    try:
        embed(["warm up"])
        return True
    except EmbeddingUnavailable:
        return False


def warm_in_background() -> threading.Thread:
    t = threading.Thread(target=warm, name="embedding-warmup", daemon=True)
    t.start()
    return t


def embed(texts: Sequence[str]) -> List[List[float]]:
    if settings.ENVIRONMENT.lower() == "testing" and not settings.EMBEDDING_IN_TESTS:
        raise EmbeddingUnavailable("Embeddings are off in unit tests.")
    return [v.tolist() for v in load().embed([t[:MAX_CHARS] or " " for t in texts], batch_size=32)]


def embed_one(text: str) -> Optional[List[float]]:
    """Vector, or None when the model is unavailable (caller labels the result)."""
    try:
        return embed([text])[0]
    except EmbeddingUnavailable:
        return None


@lru_cache(maxsize=2048)
def _query(text: str):
    return tuple(embed([text])[0])


def embed_query(text: str) -> Optional[List[float]]:
    """Vector of a short search phrase; cached because the same phrases repeat and vectors never change."""
    try:
        return list(_query(text.strip().lower()[:200]))
    except EmbeddingUnavailable:
        return None


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na, nb = sum(x * x for x in a) ** 0.5, sum(x * x for x in b) ** 0.5
    return dot / (na * nb) if na and nb else 0.0
