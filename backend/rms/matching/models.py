import logging
import threading

import numpy as np

from rms.config import get_settings

logger = logging.getLogger(__name__)

# One lock serialises model loading and inference; torch already uses all CPU cores per call.
_lock = threading.RLock()
_embedder = None
_reranker = None


def get_embedder():
    global _embedder
    with _lock:
        if _embedder is None:
            from sentence_transformers import SentenceTransformer

            settings = get_settings()
            logger.info("Loading embedding model %s", settings.embedding_model)
            _embedder = SentenceTransformer(settings.embedding_model, device=settings.model_device)
        return _embedder


def get_reranker():
    global _reranker
    with _lock:
        if _reranker is None:
            from sentence_transformers import CrossEncoder

            settings = get_settings()
            logger.info("Loading reranker model %s", settings.reranker_model)
            _reranker = CrossEncoder(settings.reranker_model, device=settings.model_device)
        return _reranker


def models_loaded() -> bool:
    return _embedder is not None and _reranker is not None


def warm_up() -> None:
    get_embedder()
    get_reranker()
    logger.info("Models ready")


def embed_texts(texts: list[str]) -> np.ndarray:
    with _lock:
        return get_embedder().encode(
            list(texts), normalize_embeddings=True, show_progress_bar=False, convert_to_numpy=True
        )


def rerank_scores(pairs: list[tuple[str, str]]) -> np.ndarray:
    if not pairs:
        return np.empty(0)
    with _lock:
        return np.asarray(get_reranker().predict(pairs, show_progress_bar=False)).reshape(-1)
