# syntax=docker/dockerfile:1

# ---------------------------------------------------------------------------
# Etapa 1 (builder): dependintele din uv.lock, intr-un venv curat.
# Cache-ul uv (~250 MB) si binarul uv raman aici si nu ajung in imaginea
# finala; doar /opt/venv este copiat mai departe.
# ---------------------------------------------------------------------------
FROM python:3.12-slim AS builder

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv

COPY --from=ghcr.io/astral-sh/uv:0.13.12 /uv /usr/local/bin/uv

WORKDIR /app

# Doar manifestele: layer-ul de dependinte se refoloseste cat timp uv.lock nu
# se schimba. Codul aplicatiei se schimba des, dependintele rar.
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project

# ---------------------------------------------------------------------------
# Etapa 2 (runtime): doar Python + venv-ul + sursele.
# ---------------------------------------------------------------------------
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH=/app/src \
    PFASIMPLU_DB_DIR=/data/db \
    PFASIMPLU_MEDIA_ROOT=/data/files \
    PFASIMPLU_LOG_DIR=/data/logs \
    PFASIMPLU_STATIC_ROOT=/app/staticfiles \
    PFASIMPLU_DEBUG=0

WORKDIR /app

# Doar venv-ul: fara cache uv, fara binarul uv, fara unelte de build.
COPY --from=builder /opt/venv /opt/venv

# pip din imaginea de baza nu este folosit la runtime (dependintele vin din venv).
RUN rm -rf /usr/local/lib/python3.12/site-packages/pip* \
           /usr/local/bin/pip*

COPY . .

# Directoarele de date (montate ca volume in docker-compose).
RUN mkdir -p /data/db /data/files /app/staticfiles

# 8000 = aplicatia web (waitress).
EXPOSE 8000

ENTRYPOINT ["./docker-entrypoint.sh"]
CMD ["python", "-m", "waitress", "--threads=6", "--listen=*:8000", "core.wsgi:application"]
