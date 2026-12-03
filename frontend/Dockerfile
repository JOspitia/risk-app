# =============================================================================
# Frontend in Docker
#
# Two stages, each with a different purpose:
#
# - **dev**: the Vite development server with hot reload. Edit code on the host
#   and the page reloads automatically.
# - **prod**: the production bundle served by nginx. This is what is deployed to
#   Vercel, so validate it manually before release.
#
# Both stages use the same image: `docker compose --profile dev up -d` and
# `docker compose --profile prod up -d` start the corresponding one.
#
# -----------------------------------------------------------------------------
# ENVIRONMENT VARIABLES
#
# `VITE_` variables are read **at build time**, not startup: Vite bakes them into
# the bundle. That is why they are build arguments in the `prod` stage and why
# `docker compose up` without rebuilding does NOT change them.
#
# This file contains **no real keys**. Variables use the
# `${VARIABLE:-default_value}` form, and defaults are public local development
# stack values printed by `supabase start`.
#
# As with the backend compose setup, GitHub push protection blocks pushes
# containing Supabase keys, as it should.
# =============================================================================

# -----------------------------------------------------------------------------
# Dependencies.
#
# This separate stage keeps the `node_modules` layer valid when source files
# change: dependencies are copied from here, not from the build context.
# -----------------------------------------------------------------------------
FROM node:24-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --legacy-peer-deps

# -----------------------------------------------------------------------------
# Development: the Vite server listening on all interfaces.
#
# `0.0.0.0` makes the container reachable from the host. If it listens only on
# `localhost`, the host browser cannot reach it.
#
# Variables are read at runtime (Vite exposes them when the dev server starts),
# so they are passed through `environment` here.
# -----------------------------------------------------------------------------
FROM node:24-alpine AS dev
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY package.json package-lock.json ./
COPY index.html tsconfig*.json vite.config.ts ./
COPY src ./src
# The design verifier (`scripts/verify-design.mjs`) runs as part of
# `npm run build`. Without this copy, the image build fails with
# "Cannot find module '/app/scripts/verify-design.mjs'".
COPY scripts ./scripts
# `public/` is optional for the app, but the directory must exist: Docker has no
# "copy if present" operation, and the image build fails with "/public: not found"
# otherwise. A `.gitkeep` keeps the directory in the repository.
COPY public ./public
EXPOSE 5173
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]

# -----------------------------------------------------------------------------
# Build: the production bundle.
#
# `VITE_` variables are passed as build arguments, the only way to include them
# in the bundle.
# -----------------------------------------------------------------------------
FROM node:24-alpine AS build
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY package.json package-lock.json ./
COPY index.html tsconfig*.json vite.config.ts ./
COPY src ./src
# The design verifier (`scripts/verify-design.mjs`) runs inside
# `npm run build`. Without this copy, the image build fails with
# "Cannot find module '/app/scripts/verify-design.mjs'".
COPY scripts ./scripts
# `public/` is optional for the app, but the directory must exist: Docker has no
# "copy if present" operation, and without the directory the image build fails
# with "/public: not found". A `.gitkeep` keeps it in the repository.
COPY public ./public
ARG VITE_SUPABASE_URL
ARG VITE_SUPABASE_PUBLISHABLE_KEY
ARG VITE_API_BASE_URL
ENV VITE_SUPABASE_URL=$VITE_SUPABASE_URL
ENV VITE_SUPABASE_PUBLISHABLE_KEY=$VITE_SUPABASE_PUBLISHABLE_KEY
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
RUN npm run build

# -----------------------------------------------------------------------------
# Production: nginx serves the bundle.
#
# `try_files` enables the single-page application: any route that is not a bundle
# file returns `index.html`, allowing the browser router to handle it.
# -----------------------------------------------------------------------------
FROM nginx:alpine AS prod
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
