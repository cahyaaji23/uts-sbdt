
# ============================================================
# STAGE 1: BUILDER
# ============================================================

FROM python:3.11-slim AS builder

WORKDIR /build

# Install Python dependencies into wheel files
COPY backend/requirements.txt ./requirements.txt

RUN pip install --no-cache-dir --upgrade pip && \
    pip wheel --no-cache-dir \
    --wheel-dir /wheels \
    -r requirements.txt


# ============================================================
# STAGE 2: RUNTIME
# ============================================================

FROM python:3.11-slim AS runtime

WORKDIR /app

# Install runtime dependencies from builder wheels
COPY --from=builder /wheels /wheels
COPY --from=builder /build/requirements.txt ./requirements.txt

RUN pip install --no-cache-dir \
    --no-index \
    --find-links=/wheels \
    -r requirements.txt && \
    rm -rf /wheels

# Copy FastAPI application
COPY backend/main.py ./main.py

# Create non-root application user
RUN useradd --create-home --shell /usr/sbin/nologin appuser && \
    chown -R appuser:appuser /app

USER appuser

# Internal container port
EXPOSE 8000

# Start FastAPI application
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
