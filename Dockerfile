# Un solo Dockerfile, dos destinos (spec deployment RN-1):
#   docker build --target dev .       -> desarrollo (dependencias de dev, recarga)
#   docker build .                    -> runtime: la imagen de producción (último stage)
# Base fijada por versión y digest; Dependabot propone las actualizaciones.
ARG PYTHON_IMAGE=python:3.11.16-slim-trixie@sha256:e41613d42d4891e4930f79523f93f81bbc7632584ec65e36ab055f41a800b41e

# --- builder: dependencias de runtime en un venv ------------------------------------------------
FROM ${PYTHON_IMAGE} AS builder
WORKDIR /build
COPY requirements.txt .
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir -r requirements.txt

# --- builder-dev: runtime + dependencias de desarrollo ---------------------------------------------
FROM builder AS builder-dev
COPY requirements-dev.txt .
RUN /opt/venv/bin/pip install --no-cache-dir -r requirements-dev.txt

# --- dev: iteración local. El código y los tests llegan montados por compose (hot reload) ---------
FROM ${PYTHON_IMAGE} AS dev
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH=/app/src \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
RUN useradd --system --no-create-home --uid 10001 appuser
WORKDIR /app
COPY --from=builder-dev /opt/venv /opt/venv
COPY src ./src
COPY data ./data
USER 10001
EXPOSE 8000
CMD ["uvicorn", "moveeasy.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]

# --- runtime: producción. Sin dependencias de dev, sin recarga, sin shell de build ---------------------
FROM ${PYTHON_IMAGE} AS runtime
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH=/app/src \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
RUN useradd --system --no-create-home --uid 10001 appuser
WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY src ./src
COPY data ./data
USER 10001
EXPOSE 8080
# Cloud Run inyecta PORT; `exec` hace que uvicorn reciba SIGTERM. APP_ENV la pone quien ejecuta.
CMD ["sh", "-c", "exec uvicorn moveeasy.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
