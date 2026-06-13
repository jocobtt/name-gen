# ============================================================================
# Baby Name Generator API - Multi-stage Dockerfile with UV
# ============================================================================
# Benefits of UV:
# - 10-100x faster than pip
# - Deterministic dependency resolution
# - Smaller Docker image size
# - Better caching with lockfile
# ============================================================================

# Stage 1: Builder - Install dependencies with UV
FROM python:3.12-slim as builder

# Install UV package manager
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# g++ required to compile fasttext from source
RUN apt-get update && \
    apt-get install -y --no-install-recommends g++ && \
    rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /work

# Copy dependency files
COPY pyproject.toml .
COPY .python-version .

# Install dependencies into /opt/venv using UV
# UV will read pyproject.toml and create a virtual environment
RUN uv venv /opt/venv && \
    . /opt/venv/bin/activate && \
    uv pip install -r pyproject.toml

# Stage 2: Runtime - Minimal image with only dependencies and code
FROM python:3.12-slim

# Install runtime dependencies (if needed for PyTorch/transformers)
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Copy virtual environment from builder
COPY --from=builder /opt/venv /opt/venv

# Set PATH to use venv
ENV PATH="/opt/venv/bin:$PATH"

# Set working directory
WORKDIR /work

# Copy application code
COPY src/ ./src/

# Train the origin classifier and bake the model binary into the image
RUN cd /work/src && python scripts/train_origin_classifier.py

# Train the conditional char-level name generator
RUN cd /work/src && python scripts/train_char_model.py

# Environment variables (can be overridden at runtime)
ARG OPENAI_API_KEY
ENV OPENAI_API_KEY=${OPENAI_API_KEY}

# Optional: Set HuggingFace model defaults
ENV HF_MODEL_NAME=Qwen/Qwen2.5-1.5B-Instruct
ENV HF_USE_QUANTIZATION=true
ENV HF_HOME=/work/.cache/huggingface

# Create cache directory for HuggingFace models
RUN mkdir -p /work/.cache/huggingface

# Pre-download sentence-transformers model to avoid cold-start delay on first search
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"

# Expose API port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/')"

# Run with uvicorn (production server)
WORKDIR /work/src
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
