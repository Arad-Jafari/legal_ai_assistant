# TaxYar SPA + nginx reverse proxy (multi-stage).
# Context must be the repository root.

FROM node:22-alpine AS build

WORKDIR /app

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
RUN npm run build


FROM nginx:1.27-alpine AS runtime

COPY docker/nginx/default.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

# nginx listens on container port 80; Compose maps host TAXYAR_HTTP_PORT (default 3100).
EXPOSE 80

HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=5 \
  CMD wget -qO- http://127.0.0.1:80/api/health/live/ | grep -q ok || exit 1

CMD ["nginx", "-g", "daemon off;"]
