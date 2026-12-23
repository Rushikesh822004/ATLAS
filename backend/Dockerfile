# ATLAS — Backend Application
FROM python:3.11-slim

LABEL maintainer="ATLAS Engineering Team"
LABEL description="ATLAS Backend — Autonomous Cloud Consequence Intelligence System"

# Security: run as non-root user
RUN groupadd -r atlas && useradd -r -g atlas atlas

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copy application source
COPY . .

# Set ownership
RUN chown -R atlas:atlas /app

USER atlas

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl -f http://localhost:${PORT:-8000}/api/v1/health || exit 1

EXPOSE 8000

CMD ["sh", "-c", "alembic -c alembic.ini upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]

