# Baby Name Generator API
#
# Layer order is chosen so the slow things are rebuilt rarely:
#   1. dependencies (only when pyproject.toml / uv.lock change), installed from the lockfile
#   2. model + dataset downloads (only when this file changes)
#   3. application source (every code change; the only cheap layer)

FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_CACHE_DIR=/tmp/uv-cache \
    PATH="/opt/venv/bin:$PATH" \
    HF_HOME=/work/.cache/huggingface

# libgomp: OpenMP runtime used by torch / scikit-learn
RUN apt-get update && \
    apt-get install -y --no-install-recommends libgomp1 && \
    rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.7.21 /uv /bin/uv

WORKDIR /work

# 1. Dependencies from the lockfile (CPU-only torch on Linux; see [tool.uv.sources]).
#    The cache mount keeps downloaded wheels across builds, so editing pyproject.toml
#    only fetches what actually changed.
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/tmp/uv-cache \
    uv sync --frozen --no-install-project --no-dev

# 2. Bake in the embedding model and name dataset so first boot doesn't download them.
#    (docker-compose mounts a named volume at HF_HOME; it is seeded from this on first use.)
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')" && \
    python -c "from datasets import load_dataset; load_dataset('jbrazzy/baby_names', split='train')"

# 3. Application code and the committed trained models (src/train/*.pkl, *.pt).
#    Retrain offline when src/train/name_origins.csv changes, then commit the outputs:
#      cd api/src && python scripts/train_origin_classifier.py && python scripts/train_char_model.py
COPY src/ ./src/

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/')"

# Single worker: the sentence-transformer, name dataset and preference models are held in
# memory per process (~0.9 GB), so more workers would multiply that.
WORKDIR /work/src
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
