# Start Docker services in the background
up:
    docker compose up -d

# Stop Docker services
down:
    docker compose down

# Run the Django dev server
run:
    uv run python manage.py runserver

# Build the front-end assets (needs Node, see .node-version); not part of `check`
assets:
    npm ci --ignore-scripts
    npm run build

# Lock checks
lockcheck:
    uv lock --check

# Ruff checks & auto-fixes
lint:
    uv run ruff check --fix .

# Ruff format
format:
    uv run ruff format .

# Mypy checks
typecheck:
    uv run mypy .

# Run Django check
djangocheck:
    uv run python manage.py check

# Django deployment check against the production settings, with dummy values
# (nothing here connects to a cloud service; a check opens the database, so it
# is an in-memory SQLite one, which leaves no file behind)
deploycheck:
    DJANGO_SETTINGS_MODULE=malaria_observer.settings.production \
    SECRET_KEY=dummy-deploy-check-secret-key-0123456789-abcdefghijklmnopqrstuvwxyz \
    ALLOWED_HOSTS=malaria.observer \
    DATABASE_URL=sqlite://:memory: \
    GS_BUCKET_NAME=dummy \
    GS_PROJECT_ID=dummy \
    SENTRY_DSN= \
    uv run python manage.py check --deploy --fail-level WARNING

# Make database migrations
makemigrations:
    uv run python manage.py makemigrations

# Run database migrations
migrate:
    uv run python manage.py migrate

# Pytest tests with coverage and fresh db
test:
    uv run pytest --create-db

# Run all checks, without migrate
check: lockcheck lint format typecheck test djangocheck deploycheck