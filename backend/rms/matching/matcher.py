from collections import Counter

import numpy as np


def create_line_chunks(sectioned_lines: list[dict], document_type: str) -> list[dict]:
    chunks = []
    for item in sectioned_lines:
        text = item["text"].strip()
        if not text:
            continue
        chunks.append({
            "chunk_id": f"{document_type}_{len(chunks) + 1:03d}",
            "document_type": document_type,
            "text": text,
            "start_line": item["line_no"],
            "end_line": item["line_no"],
            "detailed_section": item["detailed_section"],
            "scoring_section": item["scoring_section"],
            "is_bullet": item["is_bullet"],
        })
    return chunks


def match_requirements(
    jd_chunks: list[dict],
    resume_chunks: list[dict],
    jd_embeddings: np.ndarray,
    resume_embeddings: np.ndarray,
    threshold: float,
) -> list[dict]:
    """Argmax matching: each JD line takes its single most similar resume line.

    Several JD lines may legitimately share one resume line, so reuse is reported, not prevented.
    """
    similarity = jd_embeddings @ resume_embeddings.T
    best_indices = similarity.argmax(axis=1)

    matches = []
    for jd_index, jd_chunk in enumerate(jd_chunks):
        best = int(best_indices[jd_index])
        resume_chunk = resume_chunks[best]
        score = round(float(similarity[jd_index, best]), 4)
        matches.append({
            "jd_line": jd_chunk["start_line"],
            "jd_text": jd_chunk["text"],
            "jd_section": jd_chunk["detailed_section"],
            "jd_scoring_section": jd_chunk["scoring_section"],
            "resume_chunk_id": resume_chunk["chunk_id"],
            "resume_line": resume_chunk["start_line"],
            "resume_text": resume_chunk["text"],
            "resume_section": resume_chunk["detailed_section"],
            "resume_scoring_section": resume_chunk["scoring_section"],
            "similarity_score": score,
            "semantic_match": score >= threshold,
        })

    reuse = Counter(m["resume_line"] for m in matches if m["semantic_match"])
    for match in matches:
        match["reuse_count"] = reuse[match["resume_line"]] if match["semantic_match"] else 0
    return matches
