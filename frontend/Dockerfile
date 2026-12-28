# syntax=docker/dockerfile:1

# ---- Build stage: compile the site to plain files ----------------------------
FROM node:22-alpine AS build
WORKDIR /site

# Install dependencies first so code changes do not invalidate this layer.
COPY package.json package-lock.json ./
RUN npm ci

COPY . .
RUN npm run build

# ---- Runtime stage: nginx, running as an unprivileged user -------------------
FROM nginxinc/nginx-unprivileged:1.29-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /site/dist /usr/share/nginx/html
EXPOSE 8080
