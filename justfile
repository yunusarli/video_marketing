# Canonical commands. Run from the repository root.
set windows-shell := ["powershell.exe", "-NoLogo", "-NoProfile", "-Command"]

api := "apps/api"

# List the commands
default:
    @just --list

# Install all dependencies and start the development database
setup:
    uv sync --project {{api}}
    pnpm install
    docker compose up -d --wait db

# Start the development database
db:
    docker compose up -d --wait db

# Run the API with reload
api:
    uv run --project {{api}} uvicorn vmp.main:app --reload --port 8000

# Run a worker
worker:
    uv run --project {{api}} python -m vmp.jobs.worker

# Run the web app
web:
    pnpm --filter @vmp/web dev

# Run the API, a worker and the web app together
dev:
    pnpm exec concurrently --names api,worker,web --kill-others-on-fail "just api" "just worker" "just web"

# Run the slow tests: real Remotion renders
test-slow:
    uv run --project {{api}} --directory {{api}} pytest -m slow

# Apply database migrations
migrate:
    uv run --project {{api}} --directory {{api}} alembic upgrade head

# Format code
format:
    uv run --project {{api}} ruff format {{api}}
    uv run --project {{api}} ruff check --fix {{api}}
    pnpm -r --if-present run format

# Lint
lint:
    uv run --project {{api}} ruff format --check {{api}}
    uv run --project {{api}} ruff check {{api}}
    pnpm -r --if-present run lint

# Type check
typecheck:
    uv run --project {{api}} pyright --project {{api}}
    pnpm -r --if-present run typecheck

# Run tests. Pass a path or pytest arguments to run a subset of the API tests.
test *args:
    uv run --project {{api}} --directory {{api}} pytest -n auto {{args}}
    pnpm -r --if-present run test

# Run only the API tests
test-api *args:
    uv run --project {{api}} --directory {{api}} pytest {{args}}

# Everything that must pass before work is done
check: lint typecheck test
