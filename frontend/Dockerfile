# RMS frontend: React (Vite) built once, served by nginx, which also forwards /api to the backend.
FROM node:20-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:1.27-alpine
# openssl hashes the optional access password at start-up.
RUN apk add --no-cache openssl && mkdir -p /etc/nginx/auth/api
# BACKEND_URL is substituted into the nginx config at container start (docker compose, Azure Container Apps).
ENV BACKEND_URL=http://backend:8000
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
COPY docker-entrypoint.d/40-access-password.sh /docker-entrypoint.d/40-access-password.sh
RUN chmod 755 /docker-entrypoint.d/40-access-password.sh
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
