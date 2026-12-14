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
FROM nginx:alpine@sha256:15306c4d74667b1bc983f3683fd35331b2eceb1325c860df6905b568b3a0ebbb AS serve
# Keep the signed Alpine packages at or above the tested patch levels.
RUN apk add --no-cache --upgrade \
    'busybox>=1.37.0-r32' 'busybox-binsh>=1.37.0-r32' \
    'ssl_client>=1.37.0-r32' 'zlib>=1.4-r0'

COPY --chmod=0644 frontend/nginx-runtime.conf /etc/nginx/nginx.conf
COPY --chmod=0644 frontend/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

USER nginx:nginx
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD wget -Y off -q -O /dev/null http://127.0.0.1:8080/ || exit 1
ENTRYPOINT ["nginx", "-g", "daemon off;"]
