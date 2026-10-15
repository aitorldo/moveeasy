# Un solo Dockerfile, dos destinos (como la API, spec deployment RN-1):
#   docker build --target dev  frontend/   -> desarrollo (código montado por compose, recarga)
#   docker build frontend/                 -> runtime: imagen de producción (último stage)
# Base fijada por versión y digest; Dependabot propone las actualizaciones.
ARG NODE_IMAGE=node:24.18.0-slim@sha256:6f7b03f7c2c8e2e784dcf9295400527b9b1270fd37b7e9a7285cf83b6951452d

# --- deps: dependencias exactas del lockfile (`npm ci`), como usuario no-root --------------------
FROM ${NODE_IMAGE} AS deps
WORKDIR /app
RUN chown node:node /app
USER node
COPY --chown=node:node package.json package-lock.json ./
RUN npm ci

# --- dev: iteración local. El código llega montado por compose (hot reload) ------------------------
FROM deps AS dev
ENV NEXT_TELEMETRY_DISABLED=1 \
    NODE_OPTIONS="--require /app/server-hooks/client-ip.cjs"
COPY --chown=node:node . .
# Directorio de la caché de Next con dueño `node`: el volumen anónimo de compose hereda el dueño
RUN mkdir -p .next
EXPOSE 3000
CMD ["npm", "run", "dev"]

# --- build: `next build` con salida standalone -------------------------------------------------------
FROM deps AS build
ENV NEXT_TELEMETRY_DISABLED=1
# La página de diagnóstico y el proxy de /health solo existen si se construye con esto en "true".
# La imagen de producción se construye SIN él (spec 04, RN-10/RN-11).
ARG NEXT_PUBLIC_ENABLE_DIAGNOSTICS=""
ENV NEXT_PUBLIC_ENABLE_DIAGNOSTICS=${NEXT_PUBLIC_ENABLE_DIAGNOSTICS}
# Clave OPCIONAL de Google Maps Embed API (spec 11b). Es pública por diseño (viaja en el iframe) y se
# restringe en Google por referrer HTTP y a esa API; no es un secreto. Vacía: solo el enlace a Google Maps.
ARG NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY=""
ENV NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY=${NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY}
COPY --chown=node:node . .
RUN npm run build

# --- runtime: producción. Sin npm, sin dependencias de desarrollo, usuario no-root -------------------
FROM ${NODE_IMAGE} AS runtime
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    NODE_OPTIONS="--require /app/server-hooks/client-ip.cjs" \
    PORT=3001 \
    HOSTNAME=0.0.0.0
# Parches de seguridad del SO publicados después de la imagen base (Trivy bloquea HIGH con parche).
RUN apt-get update \
    && apt-get -y --no-install-recommends upgrade \
    && rm -rf /var/lib/apt/lists/*
# La app no necesita npm, npx, corepack ni yarn en ejecución (traen dependencias con CVE y en
# producción no debe poder hacerse `npm install`).
RUN rm -rf /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/corepack \
        /usr/local/bin/npm /usr/local/bin/npx /usr/local/bin/corepack /opt/yarn-v* \
        /usr/local/bin/yarn /usr/local/bin/yarnpkg
WORKDIR /app
COPY --from=build --chown=node:node /app/.next/standalone ./
COPY --from=build --chown=node:node /app/.next/static ./.next/static
# El standalone no incluye public/ (imágenes del login, spec 14a)
COPY --from=build --chown=node:node /app/public ./public
COPY --chown=node:node server-hooks/client-ip.cjs ./server-hooks/client-ip.cjs
USER node
EXPOSE 3001
CMD ["node", "server.js"]
