SHELL := /bin/zsh
.DEFAULT_GOAL := help

ifneq (,$(wildcard .env))
include .env
export
endif

COMPOSE ?= docker compose --project-name pharma-intelligence
API_HOST ?= 0.0.0.0
API_PORT ?= 8001
WEB_HOST ?= 0.0.0.0
WEB_PORT ?= 5174
API_PYTHON ?= .venv/bin/python
API_UVICORN ?= .venv/bin/uvicorn
NPM ?= npm

.PHONY: help infra-up infra-down infra-logs api web test check

help:
	@printf "%s\n" "Available commands:"
	@printf "%s\n" "  make infra-up    Start PostgreSQL and Redis"
	@printf "%s\n" "  make infra-down  Stop local infrastructure without deleting volumes"
	@printf "%s\n" "  make infra-logs  Follow PostgreSQL and Redis logs"
	@printf "%s\n" "  make api         Run FastAPI with reload"
	@printf "%s\n" "  make web         Run Vite dev server"
	@printf "%s\n" "  make test        Run backend tests and frontend build"
	@printf "%s\n" "  make check       Run local validation checks"

infra-up:
	$(COMPOSE) up -d postgres redis

infra-down:
	$(COMPOSE) down

infra-logs:
	$(COMPOSE) logs -f postgres redis

api:
	cd apps/api && $(API_UVICORN) app.main:app --host $(API_HOST) --port $(API_PORT) --reload --no-access-log

web:
	cd apps/web && VITE_API_BASE_URL=$${VITE_API_BASE_URL:-http://localhost:$(API_PORT)} $(NPM) run dev -- --host $(WEB_HOST) --port $(WEB_PORT)

test:
	cd apps/api && $(API_PYTHON) -m pytest
	cd apps/web && $(NPM) run build

check:
	$(COMPOSE) config
	cd apps/api && $(API_PYTHON) -m compileall app tests alembic
	cd apps/api && $(API_PYTHON) -m pytest
	cd apps/web && $(NPM) run build
