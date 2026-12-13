# syntax=docker/dockerfile:1

# ── Etap budowania ──────────────────────────────────────────────────────
FROM node:24-slim AS build

WORKDIR /app

COPY frontend/package.json frontend/package-lock.json ./
COPY frontend/patches ./patches
RUN npm ci

COPY frontend/ ./
# Adres backendu wchodzi do bundla w czasie budowania — Vite podmienia
# `import.meta.env.*` na stałe, więc nie da się go zmienić po zbudowaniu.
ARG VITE_API_BASE_URL=http://localhost:8000
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
RUN npm run build

# ── Etap serwowania ─────────────────────────────────────────────────────
# Osobny obraz, żeby do wyniku nie trafił ani node_modules, ani kod
# źródłowy — sam zbudowany katalog dist.
FROM nginxinc/nginx-unprivileged:stable-alpine@sha256:f5116ed4606f3eb015dd4a8e28cb9b351476dc0ad4bc6e9f93b19cec130cdf03 AS serve

COPY --from=build /app/dist /usr/share/nginx/html
COPY --chmod=0644 frontend/nginx.conf /etc/nginx/conf.d/default.conf

USER 101:101
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD wget -Y off -q -O /dev/null http://127.0.0.1:8080/ || exit 1
