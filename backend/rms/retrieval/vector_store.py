import threading
import uuid
from pathlib import Path

import numpy as np
from qdrant_client import QdrantClient, models

from rms.matching.models import embed_texts, rerank_scores

COLLECTION_NAME = "recruitment_documents"


class EvidenceStore:
    """Qdrant index of JD and resume lines; BGE retrieves, the cross-encoder ranks."""

    def __init__(self, path: Path | None = None, url: str | None = None):
        self._client = QdrantClient(url=url) if url else QdrantClient(path=str(path))
        # Embedded Qdrant is not safe for concurrent writers.
        self._lock = threading.Lock()

    def index(self, chunks: list[dict], embeddings: np.ndarray, document_id: str, candidate_id: str) -> int:
        if len(chunks) != len(embeddings):
            raise ValueError("Chunk and embedding counts do not match.")

        points = [
            models.PointStruct(
                id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{document_id}:{chunk['chunk_id']}")),
                vector=vector.tolist(),
                payload={**chunk, "document_id": document_id, "candidate_id": candidate_id},
            )
            for chunk, vector in zip(chunks, embeddings)
        ]
        with self._lock:
            if not self._client.collection_exists(COLLECTION_NAME):
                self._client.create_collection(
                    collection_name=COLLECTION_NAME,
                    vectors_config=models.VectorParams(size=int(embeddings.shape[1]), distance=models.Distance.COSINE),
                )
            self._client.upsert(collection_name=COLLECTION_NAME, points=points, wait=True)
        return len(points)

    def search(self, query_text: str, document_id: str, top_k: int = 5, final_k: int = 5, rerank_query: str | None = None) -> list[dict]:
        query_vector = embed_texts([query_text])[0].tolist()
        with self._lock:
            points = self._client.query_points(
                collection_name=COLLECTION_NAME,
                query=query_vector,
                query_filter=models.Filter(
                    must=[models.FieldCondition(key="document_id", match=models.MatchValue(value=document_id))]
                ),
                limit=top_k,
                with_payload=True,
            ).points
        if not points:
            return []

        rank_text = rerank_query or query_text
        ce_scores = rerank_scores([(rank_text, point.payload["text"]) for point in points])
        ranked = np.argsort(ce_scores)[::-1][:final_k]

        return [
            {
                "document_id": document_id,
                "chunk_id": points[i].payload["chunk_id"],
                "line": points[i].payload["start_line"],
                "section": points[i].payload.get("scoring_section", "other"),
                "text": points[i].payload["text"],
                "bge_similarity": round(float(points[i].score), 4),
                "reranker_score": round(float(ce_scores[i]), 4),
            }
            for i in map(int, ranked)
        ]
