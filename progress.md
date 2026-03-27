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

### 2026-03-27 — TASK-003: Модуль конфигурации (pydantic-settings) + .env.example
- `foreman_expense_bot/config.py`: Settings(BaseSettings) с bot_token, database_url, redis_url, google_service_account_json, llm_vision_model, llm_text_model
- model_config с env_file=".env", get_settings() с lru_cache
- `.env.example` со всеми переменными и комментариями
- `.env` уже в .gitignore
- Removed template `example.py` + `test_example/`, removed doctest pytest options
- deptry: added pydantic to DEP002 ignore, removed pydantic-settings (now used)
- `tests/test_config.py`: 2 теста (all env vars + defaults)
- `make format && make lint && make test` — all green
- **Status: done**

### 2026-03-27 — TASK-004: Docker-compose: PostgreSQL + Redis для локальной разработки
- `docker-compose.yml`: db (postgres:16-alpine), redis (redis:7-alpine) с профилем `infra`; bot (profile `app`) с depends_on + healthchecks
- Порты настраиваются через env vars (`POSTGRES_PORT`, `REDIS_PORT`), defaults 5435/6381 чтобы не конфликтовать с другими проектами
- `.env.example` обновлён с новыми портами
- Dockerfile: CMD обновлён на `python -m foreman_expense_bot.bot.main`
- Volume `pgdata` для персистентности данных PostgreSQL
- Healthchecks: `pg_isready` для db, `redis-cli ping` для redis
- Все тест-шаги пройдены: infra up, psql SELECT 1, redis-cli PONG
- `make lint && make test` — all green
- **Status: done**

### 2026-03-27 — TASK-005: SQLAlchemy async engine + session factory + Alembic
- `foreman_expense_bot/db.py`: create_async_engine, async_sessionmaker (expire_on_commit=False), DeclarativeBase, get_session() async generator
- Engine URL from Settings.database_url (asyncpg driver)
- Alembic initialized via `alembic init --template pyproject_async` — config in `[tool.alembic]` in pyproject.toml, async env.py from official template
- `env.py`: URL set dynamically from Settings, target_metadata = Base.metadata
- deptry: removed alembic and sqlalchemy from DEP002 ignore (now used in code)
- `make format && make lint && make test` — all green
- **Status: done**
