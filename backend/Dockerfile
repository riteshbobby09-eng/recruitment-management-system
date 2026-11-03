# RMS backend: FastAPI + BGE embeddings + cross-encoder + Qdrant (embedded) + LangGraph.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/app/models \
    DATA_DIR=/app/data \
    CREDENTIALS_DIR=/app/credentials

WORKDIR /app/backend

# CPU-only PyTorch keeps the image ~2 GB smaller than the default CUDA build.
COPY requirements.txt .
RUN pip install --index-url https://download.pytorch.org/whl/cpu torch \
 && pip install -r requirements.txt

# Bake the model weights into the image so a container starts without a ~550 MB download.
RUN python -c "from sentence_transformers import SentenceTransformer, CrossEncoder; \
SentenceTransformer('BAAI/bge-base-en-v1.5'); CrossEncoder('cross-encoder/ms-marco-MiniLM-L-6-v2')"

COPY config ./config
COPY rms ./rms

RUN useradd --create-home --uid 10001 rms \
 && mkdir -p /app/data /app/credentials \
 && chown -R rms:rms /app
USER rms

# Cases, job openings, the Qdrant index and uploads live here; mount a volume to keep them.
VOLUME ["/app/data", "/app/credentials"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health', timeout=4)"

CMD ["uvicorn", "rms.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
