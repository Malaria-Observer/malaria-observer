# Stage 1 — front-end assets (Tailwind CSS, vendored JS and fonts)
FROM node:24-bookworm-slim AS assets

WORKDIR /app

# Copy the package files first so Docker can cache the install layer
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts

# The Tailwind build reads the templates and scripts, so it needs the rest of the source
COPY . .
RUN npm run build


# Stage 2 — build
FROM python:3.13-slim-bookworm AS builder

# One uv version everywhere: keep in step with `version:` of setup-uv in
# ci.yml and backup-staging.yml, the sandbox and the Mac.
COPY --from=ghcr.io/astral-sh/uv:0.13.13 /uv /uvx /usr/local/bin/

WORKDIR /app

RUN apt-get update --yes --quiet && apt-get install --yes --quiet --no-install-recommends \
    build-essential \
    libpq-dev \
    libjpeg62-turbo-dev \
    zlib1g-dev \
    libwebp-dev \
 && rm -rf /var/lib/apt/lists/*

# Copy dependency files first so Docker can cache this layer
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev

# Copy all the files except the ones in .dockerignore
COPY . .

# Only the built assets come across from the Node stage, not node_modules
COPY --from=assets /app/malaria_observer/static/dist ./malaria_observer/static/dist


# Stage 3 — runtime
FROM python:3.13-slim-bookworm AS runtime

WORKDIR /app

RUN apt-get update --yes --quiet && apt-get install --yes --quiet --no-install-recommends \
    libpq5 \
    libjpeg62-turbo \
    libwebp7 \
 && rm -rf /var/lib/apt/lists/*

RUN useradd django && chown django:django /app

RUN mkdir -p /app/media && chown django:django /app/media

COPY --from=builder --chown=django:django /app /app

ENV PATH="/app/.venv/bin:$PATH"

USER django

EXPOSE 8080

# Collect static files (dummy values — this step never touches the real DB)
RUN SECRET_KEY=dummy DATABASE_URL=sqlite:///dummy.db GS_BUCKET_NAME=dummy GS_PROJECT_ID=dummy DJANGO_SETTINGS_MODULE=malaria_observer.settings.base \
    python manage.py collectstatic --noinput --clear

# --no-control-socket: gunicorn (25.1+) otherwise tries to open a control socket
# for its gunicornc tool under $HOME, which the django user cannot write to.
CMD ["gunicorn", "malaria_observer.wsgi:application", "--bind", "0.0.0.0:8080", "--no-control-socket"]