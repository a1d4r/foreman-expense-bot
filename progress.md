# Progress Log

## Format
Each entry: date, task ID, agent summary, status.

---

### 2026-03-27 — TASK-001: Инициализация проекта
- Сгенерирован проект из `a1d4r/python-project-template` (Python 3.13, line_length=99, github)
- Flat layout: `foreman_expense_bot/` в корне
- pyproject.toml: ruff (select=ALL, кириллица), mypy (strict + pydantic), pytest, coverage
- Makefile: install, format, lint, test
- Dockerfile (multi-stage), docker-compose.yml, .pre-commit-config.yaml
- .editorconfig, .gitignore, .dockerignore
- git init + `make install/format/lint/test` — всё зелёное
- **Status: done**

### 2026-03-27 — TASK-002: Добавление зависимостей проекта
- Main deps: aiogram 3.26, sqlalchemy[asyncio] 2.0, alembic, asyncpg, aiogoogle, pydantic-ai, pydantic-settings, redis[hiredis]
- Dev deps: pytest-asyncio (asyncio_mode="auto" added to pyproject.toml)
- aiosqlite NOT added (tests use real PostgreSQL)
- deptry DEP002 ignore list updated for not-yet-used deps
- ruff: added CPY + DOC to ignore list (pre-existing template issues)
- `make format && make lint && make test` — all green
- **Status: done**
