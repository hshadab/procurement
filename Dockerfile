# Verifiable Procurement Demo - Dockerfile
# Multi-stage build for optimized production image

# ============================================================================
# Stage 1: Builder
# ============================================================================
FROM python:3.11-slim as builder

WORKDIR /build

# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first for layer caching
COPY requirements.txt .

# Create virtual environment and install dependencies
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# ============================================================================
# Stage 2: Production
# ============================================================================
FROM python:3.11-slim as production

# Labels
LABEL maintainer="Verifiable Procurement Team"
LABEL description="AI-driven procurement approval with zkML proof of policy compliance"
LABEL version="0.1.0"

# Create non-root user
RUN groupadd -r procurement && useradd -r -g procurement procurement

WORKDIR /app

# Copy virtual environment from builder
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy application code
COPY --chown=procurement:procurement python/ ./python/
COPY --chown=procurement:procurement web/ ./web/
COPY --chown=procurement:procurement model/ ./model/
COPY --chown=procurement:procurement config/ ./config/
COPY --chown=procurement:procurement sample_quotes/ ./sample_quotes/

# Create data directory
RUN mkdir -p /app/data && chown procurement:procurement /app/data

# Environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    FLASK_HOST=0.0.0.0 \
    FLASK_PORT=5001

# Switch to non-root user
USER procurement

# Expose port
EXPOSE 5001

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:5001/health')" || exit 1

# Run the application
CMD ["python", "web/app.py"]
