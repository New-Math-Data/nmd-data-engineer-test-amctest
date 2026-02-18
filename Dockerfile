# =============================================================================
# Multi-stage Dockerfile for Local Testing
# =============================================================================
#
# This Dockerfile creates a slim Python container for local task execution
# via docker-compose. It uses uv for fast dependency installation.
#
# Build: docker build -t bluetail-poc .
# Run:   docker run -e EXTRACTION_PROFILE=default bluetail-poc python -m src.tasks.process_document

# =============================================================================
# Stage 1: Builder - Install dependencies with uv
# =============================================================================
FROM python:3.12-slim AS builder

# Install uv for fast dependency resolution
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

# Copy files needed for dependency installation
# README.md is required by pyproject.toml
COPY pyproject.toml uv.lock README.md ./

# Create virtual environment and install dependencies (production only)
RUN uv sync --frozen --no-dev

# =============================================================================
# Stage 2: Runtime - Slim final image
# =============================================================================
FROM python:3.12-slim

WORKDIR /app

# Copy virtual environment from builder
COPY --from=builder /app/.venv /app/.venv

# Copy application code
COPY src/ ./src/
COPY config/ ./config/

# Set PATH to use the virtual environment
ENV PATH="/app/.venv/bin:$PATH"

# Default environment variables
ENV PYTHONUNBUFFERED=1
ENV APP_LOG_FORMAT=json

# No CMD - docker-compose or CLI provides the command:
#   python -m src.tasks.process_document
