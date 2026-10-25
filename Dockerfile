# Un solo Dockerfile, dos destinos (spec deployment RN-1):
#   docker build --target dev .       -> desarrollo (dependencias de dev, recarga)
#   docker build .                    -> runtime: la imagen de producción (último stage)
# Base fijada por versión y digest; Dependabot propone las actualizaciones.
ARG PYTHON_IMAGE=python:3.11.16-slim-trixie@sha256:e41613d42d4891e4930f79523f93f81bbc7632584ec65e36ab055f41a800b41e

# --- builder: dependencias de runtime en un venv ------------------------------------------------
FROM ${PYTHON_IMAGE} AS builder
WORKDIR /build
COPY requirements.txt .
# El venv se crea SIN pip/setuptools/wheel: se instala con el pip del sistema (--python).
RUN python -m venv --without-pip /opt/venv \
    && pip --python /opt/venv/bin/python install --no-cache-dir -r requirements.txt

# --- builder-dev: runtime + dependencias de desarrollo ---------------------------------------------
FROM builder AS builder-dev
COPY requirements-dev.txt .
RUN pip --python /opt/venv/bin/python install --no-cache-dir -r requirements-dev.txt

# --- dev: iteración local. El código y los tests llegan montados por compose (hot reload) ---------
FROM ${PYTHON_IMAGE} AS dev
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH=/app/src \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
RUN useradd --system --no-create-home --uid 10001 appuser
WORKDIR /app
COPY --from=builder-dev /opt/venv /opt/venv
COPY --chmod=a+rX src ./src
COPY --chmod=a+rX data ./data
USER 10001
EXPOSE 8000
CMD ["uvicorn", "moveeasy.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]

# --- runtime: producción. Sin dependencias de dev, sin recarga, sin shell de build ---------------------
FROM ${PYTHON_IMAGE} AS runtime
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH=/app/src \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
# Parches de seguridad del SO publicados después de la imagen base (Trivy bloquea HIGH con parche).
# Cuando la base ya los traiga, esto no hace nada. Sin listas de apt en la capa final.
RUN apt-get update \
    && apt-get -y --no-install-recommends upgrade \
    && rm -rf /var/lib/apt/lists/*
# La app no necesita pip, setuptools ni wheel en ejecución: se quitan (su setuptools vendoriza
# jaraco.context y wheel con CVE) y así tampoco se puede hacer `pip install` en producción.
RUN python -m pip uninstall -y pip setuptools wheel
RUN useradd --system --no-create-home --uid 10001 appuser
WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY --chmod=a+rX src ./src
COPY --chmod=a+rX data ./data
USER 10001
EXPOSE 8080
# Cloud Run inyecta PORT; `exec` hace que uvicorn reciba SIGTERM. APP_ENV la pone quien ejecuta.
# --no-proxy-headers: la IP del cliente la resuelve la propia aplicación (`resolve_client_ip`, spec 05b
# RN-07/RN-11). Sin él, una variable FORWARDED_ALLOW_IPS permitiría a uvicorn sustituir la IP por la
# primera entrada de X-Forwarded-For, que la escribe el cliente.
CMD ["sh", "-c", "exec uvicorn moveeasy.main:app --host 0.0.0.0 --port ${PORT:-8080} --no-proxy-headers"]
