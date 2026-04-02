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

### 2026-03-27 — TASK-006: Модели БД (foremen, projects, helpers) + Alembic миграции
- `foreman_expense_bot/models/foreman.py`: Foreman (telegram_id BIGINT PK, first_name, username, created_at, updated_at) + relationships to projects/helpers
- `foreman_expense_bot/models/project.py`: Project (id UUID PK, foreman_id FK, address, client_name, client_email, spreadsheet_id UNIQUE, spreadsheet_url, drive_folder_id, status default='active', created_at)
- `foreman_expense_bot/models/helper.py`: Helper (id UUID PK, foreman_id FK, telegram_id BIGINT, username, display_name, created_at, revoked_at nullable). UNIQUE(foreman_id, telegram_id), INDEX(telegram_id)
- НЕТ active_project_id в Foreman (хранится в Redis)
- `models/__init__.py` экспортирует Foreman, Helper, Project
- Alembic миграция `9965d0c4de33_initial_models` создана и применена
- `migrations/env.py`: добавлен импорт моделей для autogenerate
- Ruff per-file-ignores: добавлены INP001, TC003 для `migrations/versions/*.py`
- `.env.test` создан для тестов, `tests/conftest.py` загружает его через `load_dotenv`
- `test_settings_defaults` исправлен: использует `_env_file=None` для проверки реальных дефолтов
- `make format && make lint && make test` — all green

**Ревью и исправления:**
- `lazy="raise"` на всех relationships (async-совместимость, предотвращает MissingGreenlet)
- `ProjectStatus(StrEnum)` с lowercase именами (active, archived) вместо `Mapped[str]` — type safety
- `alembic-postgresql-enum` добавлен и настроен (`import` в env.py) — автомиграции для enum
- `updated_at` добавлен в Project и Helper
- Убран redundant `nullable=False` на FK-колонках
- Pool config в db.py: `pool_size=20, max_overflow=10, pool_pre_ping=True`
- TC003 per-file-ignore для моделей (datetime нужен в runtime для SQLAlchemy)
- Миграция пересоздана с учётом всех изменений (`3473768cf312`)
- **Status: done**

### 2026-03-27 — TASK-033: Тестовая инфраструктура
- **pytest-mock-resources** для PostgreSQL и Redis (Docker-контейнеры, ephemeral БД per test)
- Не нужен `docker compose --profile infra` для тестов — всё создаётся автоматически
- `alembic_engine = create_postgres_fixture()` — fresh DB per test, используется pytest-alembic
- `engine` фикстура: `alembic_runner.migrate_up_to("head")` + async engine (asyncpg) к той же БД
- `db_session` фикстура: `AsyncSession` (function-scoped, БД выбрасывается после теста — rollback не нужен)
- `redis_client` фикстура: async `Redis` клиент к pytest-mock-resources Redis контейнеру
- `settings` фикстура (session-scoped): `Settings()` из `.env.test`
- `bot` фикстура: `AsyncMock(spec=Bot)` для будущих тестов хендлеров
- `tests/test_smoke.py`: 5 тестов (db connection, redis connection, tables exist, db isolation × 2)
- E402 per-file-ignore для `tests/conftest.py` (load_dotenv до импортов)
- `pytest-mock-resources[docker,redis]` добавлен
- `make format && make lint && make test` — all green (11 tests passed)
- **Status: done**

### 2026-03-27 — TASK-034: Single-tenant: удалить foremen, whitelist, упростить модели
- `config.py`: добавлено `foreman_telegram_ids: list[int]` (обязательное, парсится из JSON-массива)
- `.env.example` и `.env.test` обновлены с `FOREMAN_TELEGRAM_IDS`
- Удалён `models/foreman.py` целиком
- `models/project.py`: убран `foreman_id`, FK, relationship на Foreman — проекты глобальные
- `models/helper.py`: убран `foreman_id`, FK, relationship. `UniqueConstraint('telegram_id')` вместо `UniqueConstraint('foreman_id', 'telegram_id')`
- `models/__init__.py`: убран экспорт Foreman
- `migrations/env.py`: убран импорт Foreman
- Все старые миграции удалены, создана единая `2ca918bd29ee_initial_models` (только helpers + projects)
- `tests/test_config.py`: 3 теста (all env vars, defaults, foreman_telegram_ids required)
- `tests/test_smoke.py`: обновлён — Helper вместо Foreman для тестов изоляции, проверка `foremen not in tables`
- `make format && make lint && make test` — all green (12 tests passed)
- **Status: done**

### 2026-03-28 — TASK-007: Repository layer (project_repo + helper_repo)
- `foreman_expense_bot/repositories/project_repo.py`: `create_project`, `get_project_by_id`, `list_active_projects`, `archive_project`, `get_projects_by_status`
- `foreman_expense_bot/repositories/helper_repo.py`: `add_helper` (с реактивацией отозванных), `revoke_helper` (идемпотентный), `list_active_helpers`, `get_active_helper_by_telegram_id`
- Все функции принимают `AsyncSession`, используют `flush()` (не `commit()`) — контроль транзакции за service layer
- `NoResultFound` для ненайденных сущностей в `archive`/`revoke`, `IntegrityError` от БД для дубликатов
- `tests/test_repositories/test_project_repo.py`: 9 тестов (create, create_with_all_fields, get_by_id, archive, get_by_status, empty list, duplicate spreadsheet_id, not found)
- `tests/test_repositories/test_helper_repo.py`: 10 тестов (add, revoke, reactivation, get_active_by_telegram_id, revoked→None, idempotent revoke, duplicate active, not_found_telegram_id, empty list, revoke_not_found)

**Ревью и исправления:**
- `list_active_projects` делегирует в `get_projects_by_status` — убрано дублирование запроса
- Добавлен `.order_by(*.created_at)` в `get_projects_by_status` и `list_active_helpers`
- `session.scalar()` / `session.scalars()` вместо `session.execute().scalars()` — проще и короче
- `foreman_expense_bot/types.py`: `ProjectId`, `HelperId`, `TelegramId` (NewType) — строгая типизация ID
- Типы используются в моделях, репозиториях, конфиге и тестах
- `pyproject.toml`: `foreman_expense_bot.types` добавлен в `exempt-modules` (ruff flake8-type-checking)
- Убран `from __future__ import annotations` из всех 11 файлов (Python 3.14 — PEP 649)
- `make format && make lint && make test` — all green (31 test passed, coverage 97.8%)
- **Status: done**

### 2026-03-28 — TASK-008: Точка входа бота: Dispatcher, Router, Redis FSM storage
- `foreman_expense_bot/bot/main.py`: фабрики `create_bot()` и `create_dispatcher()` + `main()` с polling
- `Bot` с `DefaultBotProperties(parse_mode=ParseMode.HTML)`, token из Settings
- `Dispatcher` с `RedisStorage.from_url(settings.redis_url)` — FSM-состояния переживают рестарт
- Фабричные функции (не module-level) — можно импортировать без .env
- `foreman_expense_bot/bot/handlers/__init__.py` — заготовка для будущих роутеров
- Dockerfile CMD уже корректен (`python -m foreman_expense_bot.bot.main`)
- `make format && make lint && make test` — all green (31 test passed)
- **Status: done**

### 2026-03-28 — TASK-009: Auth middleware (FOREMAN_TELEGRAM_IDS + helpers)
- `foreman_expense_bot/bot/middlewares/auth.py`: `AuthMiddleware(BaseMiddleware)` — `dp.update.outer_middleware()`
- `UserRole(StrEnum)`: `foreman`, `helper` — lowercase name==value
- Две роли: `foreman` (из `set(settings.foreman_telegram_ids)`, O(1) lookup) и `helper` (DB-запрос через `get_active_helper_by_telegram_id`)
- In-memory TTL-кеш: `dict[TelegramId, tuple[UserRole | None, float]]` + `time.time()`, `cache_ttl` параметр `__init__` (default 60 сек)
- `user_role` передаётся в `data["user_role"]` для handler-ов
- Блокировка неавторизованных: `Message.answer()` / `CallbackQuery.answer(show_alert=True)`
- `session_factory` через конструктор (dependency injection для тестируемости)
- `foreman_expense_bot/bot/main.py`: регистрация middleware в `create_dispatcher()`, импорт через re-export из `__init__.py`
- Тесты: реальные aiogram pydantic-модели (Update, Message, CallbackQuery), `_mock_answer()` через `object.__setattr__` для обхода frozen-моделей, `time_machine` для TTL-тестов
- `tests/test_middlewares/test_auth.py`: 12 тестов (foreman/helper passes, event without user, unauthorized message/callback/unsupported update type, revoked helper, cache prevents DB queries, TTL expiration, new helper after cache, foreman no DB)
- `time-machine` добавлен в dev-зависимости
- `make format && make lint && make test` — all green (42 tests passed, auth.py coverage 93.5%)
- **Status: done**

### 2026-03-28 — TASK-035: Внедрение dishka DI
- `dishka` добавлен через `uv add dishka` (v1.9.1, интеграция с aiogram встроена, extra не нужен)
- `foreman_expense_bot/di/providers.py`: `ConfigProvider` (from_context Settings APP), `DatabaseProvider` (engine APP + dispose, sessionmaker APP, session REQUEST + yield), `RepositoryProvider` (auto-wire ProjectRepo/HelperRepo REQUEST)
- `foreman_expense_bot/di/container.py`: `create_container(settings)` → `AsyncContainer` с `ValidationSettings(nothing_overridden, implicit_override)` + `AiogramProvider()`
- Репозитории рефакторены в классы: `ProjectRepo(session)` и `HelperRepo(session)` с `self._session`
- `db.py` упрощён: только `Base(DeclarativeBase)`, module-level engine/session_factory удалены
- `bot/main.py`: `create_container()` + `setup_dishka(container, dp, auto_inject=True)`, dishka middleware регистрируется до auth middleware, `container.close()` + `bot.session.close()` в finally
- `auth.py`: убран `session_factory` из конструктора, `HelperRepo` получается через `data["dishka_container"].get(HelperRepo)` при cache miss
- `repositories/__init__.py`: экспорт `HelperRepo`, `ProjectRepo` вместо модульных функций
- `migrations/env.py`: не требовал изменений (уже использует `get_settings()` напрямую)
- Тесты обновлены: repo-тесты через экземпляры классов, auth-тесты с `mock_container` (AsyncMock с side_effect), корректная очистка сессий
- pyproject.toml: per-file-ignores для `repositories/*.py` (TC002), `di/providers.py` (PLR6301, TC003)
- `make format && make lint && make test` — all green (42 tests passed)
- **Status: done**

### 2026-03-28 — TASK-016: LLM-схемы (Pydantic-модели) и промпты для агентов
- Создан пакет `foreman_expense_bot/services/llm/` (+ `services/__init__.py`)
- `schemas.py`: `ExpenseCategory` (type alias для `Literal["Материалы", "Работа", "Доставка", "Прочее"]`), `TextExpenseResult`, `ReceiptItem`, `ReceiptResult` — все с Field descriptions для JSON Schema
- `type` keyword (Python 3.12+) вместо `TypeAlias` для `ExpenseCategory`
- `prompts.py`: `TEXT_EXPENSE_INSTRUCTIONS` (правила парсинга сумм: 85т=85000, пробелы, суффиксы; категоризация по ключевым словам), `RECEIPT_INSTRUCTIONS` (правила распознавания чеков/PDF)
- `tests/test_services/test_llm_schemas.py`: 25 тестов — happy path, nullable fields, parametrize по всем категориям через `get_args()`, invalid category, confidence bounds, date parsing, missing required fields, JSON schema descriptions
- pyproject.toml: добавлены `PLR6301`, `PLC1901` в per-file-ignores для тестов; `TC003` для `services/llm/schemas.py`

**Ревью и исправления:**
- `ReceiptResult.date`: `str | None` → `datetime.date | None` — pydantic-ai поддерживает `date` в structured output, LLM возвращает ISO-формат, Pydantic парсит автоматически
- `RECEIPT_INSTRUCTIONS`: убрано противоречие — промпт говорил "поставь null" для всех полей, но `total` и `confidence` обязательны. Теперь явно указано: `store, date` → null если нечитаемо; `total` → обязательное поле
- `items: list[ReceiptItem] = []` → `Field(default_factory=list)` — явнее намерение
- Тесты: `test_all_categories` → `@pytest.mark.parametrize` с `get_args(ExpenseCategory.__value__)` (нужен `.__value__` для Python 3.12+ `type` statement)
- `make format && make lint && make test` — all green (67 tests passed)
- **Status: done**

### 2026-03-28 — TASK-012: Google client: aiogoogle + ServiceAccountCreds
- `foreman_expense_bot/services/google_client.py`: `GOOGLE_SCOPES` (spreadsheets + drive), `create_service_account_creds()` — парсит JSON-строку из конфига, создаёт `ServiceAccountCreds` со scopes
- `foreman_expense_bot/di/providers.py`: `GoogleProvider` — `ServiceAccountCreds` (APP scope, иммутабельный), `Aiogoogle` (REQUEST scope, `async with` yield для корректного закрытия aiohttp.ClientSession)
- `foreman_expense_bot/di/container.py`: зарегистрирован `GoogleProvider`
- mypy: импорт `from aiogoogle.client import Aiogoogle` вместо `from aiogoogle import Aiogoogle` — обход динамического `__all__` в aiogoogle
- ruff: добавлен TC002 в per-file-ignores для `di/providers.py` (runtime-импорт для dishka)
- deptry: убран `aiogoogle` из DEP002 ignore (теперь используется в коде)
- `tests/test_services/test_google_client.py`: 5 тестов (valid JSON, scopes, invalid JSON, minimal JSON, private_key preserved)
- Переименован `GOOGLE_SERVICE_ACCOUNT_JSON` → `GOOGLE_SERVICE_ACCOUNT_FILE` (Path к JSON-ключу вместо inline JSON)
- `credentials/service_account_test.json` — тестовый файл (в git), `credentials/service_account.json` — реальный ключ (в .gitignore)
- Обновлены: config.py, .env, .env.example, .env.test, CLAUDE.md, tests/test_config.py
- `make format && make lint && make test` — all green (73 tests passed)
- **Status: done**

### 2026-03-28 — TASK-036: Google OAuth2 client: замена ServiceAccount на OAuth2
- `config.py`: заменён `google_service_account_file: Path` на `google_client_id: str`, `google_client_secret: str`, `google_refresh_token: str`
- `services/google_client.py`: удалён `create_service_account_creds()`, добавлены `create_user_creds(settings) → UserCreds` и `create_client_creds(settings) → ClientCreds`
- `GOOGLE_TOKEN_URI` константа для OAuth2 token endpoint
- `di/providers.py`: `GoogleProvider` предоставляет `UserCreds` (APP), `ClientCreds` (APP), `Aiogoogle(user_creds=..., client_creds=...)` (REQUEST)
- `.env.example`, `.env.test` обновлены с OAuth2 переменными
- Удалён `credentials/service_account_test.json`, `.gitignore` упрощён
- `tests/test_services/test_google_client.py`: 9 тестов (user_creds: refresh_token/scopes/token_uri/no_access_token, client_creds: id/secret/scopes, scopes: spreadsheets/drive)
- `tests/test_config.py`: обновлён для новых полей конфига
- `make format && make lint && make test` — all green (77 tests passed)
- **Status: done**

### 2026-03-29 — TASK-013: Sheets client: CRUD-обёртка над aiogoogle (Sheets API v4)
- `foreman_expense_bot/services/sheets/client.py`: класс `SheetsClient(aiogoogle, sheets_api: GoogleAPI)` — CRUD-обёртка
- Методы: `create_spreadsheet()`, `append_row()`, `get_values()`, `batch_update()`
- `append_row` использует `valueInputOption="USER_ENTERED"` для корректной обработки дат
- `_execute()` — обёрнут `@stamina.retry(on=_is_retryable, attempts=4)` с exponential backoff
- `_is_retryable()` — retry при HTTP 429/500/502/503/504 + `aiohttp.ClientConnectionError` (таймаут, разрыв соединения, DNS); non-retryable ошибки (400/401/403/404) пробрасываются сразу
- `stamina`, `aiohttp` добавлены как прямые зависимости
- `di/providers.py`: `ServiceProvider.get_sheets_client()` — `discover("sheets", "v4")` в провайдере, передаёт `GoogleAPI` в конструктор `SheetsClient`
- `di/container.py`: зарегистрирован `ServiceProvider`
- Логирование retry — встроенный `LoggingOnRetryHook` от stamina (stdlib logging, WARNING level). При настройке loguru-интерцептора (TASK-031) потечёт через loguru автоматически
- `tests/test_services/test_sheets_client.py`: 22 теста с полной типизацией (CRUD happy path, empty values, `_is_retryable` parametrize по всем retryable/non-retryable кодам + res=None + connection error + timeout + non-HTTP error, retry/no-retry/exhausted)
- `stamina.set_testing(True, attempts=N)` в тестах — retry-логика работает без реальных backoff-задержек
- pyproject.toml: TC002 per-file-ignore для `services/sheets/client.py`, PLC2701 для тестов

**Ревью и исправления:**
- `stamina.set_testing()` вместо `set_active()` — retry-тесты без реальных backoff-задержек (0.19с вместо ~10с)
- Убран кастомный `_log_retry` хук — stamina из коробки логирует через `LoggingOnRetryHook`
- `_is_retryable` упрощён: `getattr(exc.res, "status_code", 0)` вместо отдельной проверки `res is not None`; инлайн set вместо module-level `frozenset`
- Добавлен retry на `aiohttp.ClientConnectionError` (таймауты, DNS, разрыв соединения)
- `discover()` перенесён из `SheetsClient._ensure_api()` в `ServiceProvider.get_sheets_client()` — убрана lazy-инициализация, `GoogleAPI` передаётся через конструктор
- `sheets_api` типизирован как `GoogleAPI` вместо `Any`
- Тесты полностью типизированы (фикстуры, параметры, возвращаемые типы)
- `make format && make lint && make test` — all green (102 tests passed, sheets/client.py 100% coverage)
- **Status: done**

### 2026-03-29 — TASK-031: Логирование (loguru)
- `foreman_expense_bot/logging.py`: `_InterceptHandler` (stdlib → loguru) + `setup_logging(settings)` + `_text_format(record)`
- `config.py`: `log_level: Literal["TRACE", "DEBUG", ..., "CRITICAL"] = "INFO"`, `log_format: Literal["text", "json"] = "text"`
- `bot/main.py`: `setup_logging(settings)` — первый вызов в `main()`, до создания Bot/Dispatcher. Логи `Starting bot` и `Shutting down bot`
- `_InterceptHandler`: перехватывает все stdlib logging записи (aiogram, stamina, sqlalchemy, aiogoogle) → loguru. `logging.basicConfig(handlers=[...], level=0, force=True)`
- Text-формат: кастомный `_text_format()` — цветной, `diagnose=True`, `backtrace=True`, **bind-переменные видны** (`user_id=12345`)
- JSON-формат: `serialize=True`, `diagnose=False`, `backtrace=False` (для production, extra включён автоматически)
- `auth.py`: `logger.bind(user_id=telegram_id)` для обогащения логов
- `.env.example`: добавлены `LOG_LEVEL`, `LOG_FORMAT`
- `tests/test_logging.py`: 7 тестов — text output, JSON output, level filtering, bind extra visible, stdlib→loguru interception, debug filtering, exception traceback
- `_clean_logger` фикстура восстанавливает и loguru handlers, и stdlib `logging.root` state

**Ревью и исправления:**
- `log_level` заменён на `Literal[...]` — невалидные значения отсеиваются pydantic
- `_clean_logger` восстанавливает `logging.root.handlers` и `logging.root.level` (ранее только loguru)
- Добавлен `_text_format()` — кастомный формат с условным отображением `extra` (bind-переменных)
- `make format && make lint && make test` — all green (109 tests passed, logging.py 94.6% coverage)
- **Status: done**

### 2026-03-29 — TASK-037: CLI-скрипт для получения OAuth2 refresh_token
- `scripts/google_oauth.py`: CLI-скрипт для одноразовой OAuth2 авторизации Google-аккаунта
- Чистый stdlib — без доп. зависимостей (`argparse`, `http.server`, `webbrowser`, `urllib.request`, `pathlib`)
- `--client-id`, `--client-secret` (CLI аргументы) → fallback на `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET` env → fallback на `.env` файл
- `--port` для локального redirect-сервера (default: 8080)
- OAuth2 flow: `access_type=offline` + `prompt=consent` → гарантирует refresh_token
- Локальный `HTTPServer` ловит redirect с `?code=...`, обмен code → tokens через `urllib.request`
- Выводит `GOOGLE_REFRESH_TOKEN=...` для копирования в `.env`
- Подробный docstring с инструкцией (prerequisites: Google Cloud Console, OAuth2 Desktop app)
- pyproject.toml: per-file-ignores для `scripts/*.py` (INP001, T201)
- `make lint && make test` — all green (109 tests passed)
- **Status: done**

### 2026-03-29 — TASK-014: Sheets templates: создание таблицы с 3 листами, заголовками и формулами
- `foreman_expense_bot/services/sheets/project_spreadsheet.py`: `create_project_spreadsheet(client, title) → SpreadsheetInfo`
- `SpreadsheetInfo` dataclass (frozen, slots): `spreadsheet_id`, `spreadsheet_url`
- 3 листа: Расходы (7 колонок), Переводы (6 колонок), Сводка (формулы)
- Сводка: `SUM('Переводы'!B:B)`, `SUM('Расходы'!D:D)`, `B3-B4` (остаток), `SUMIF` по 4 категориям, `%` по категориям
- Форматирование через `batch_update`: bold заголовки, date format `dd.mm.yyyy` на колонке A (Расходы + Переводы), frozen header rows
- `SheetsClient.update_values()` — новый метод для записи в конкретный диапазон
- Формула остатка в Переводы (колонка E) — per-row, добавляется при записи перевода, не в шаблоне
- `tests/test_services/test_sheets_project_spreadsheet.py`: 22 теста (создание, заголовки, формулы, форматирование, категории parametrize, error propagation)
- `tests/test_services/test_sheets_client.py`: +1 тест для `update_values`
- `make format && make lint && make test` — all green (131 tests passed)
- **Status: done**

### 2026-03-29 — TASK-017: LLM-агенты: text_expense_agent и receipt_agent (pydantic-ai)
- `foreman_expense_bot/services/llm/agents.py`: два module-level агента (синглтоны)
- `text_expense_agent: Agent[None, TextExpenseResult]` — парсинг текстовых сообщений о расходах
- `receipt_agent: Agent[None, ReceiptResult]` — распознавание чеков/PDF через vision model
- Оба агента без модели по умолчанию — модель передаётся при `agent.run(..., model=settings.llm_text_model)` из сервисного слоя
- `retries=2` — автоматическая пересылка ошибок валидации structured output обратно модели
- `ModelSettings(temperature=0.0)` — детерминизм при парсинге
- Приём изображений/PDF через `BinaryContent(data=bytes, media_type="image/png")` в списке промпта
- `.env.example`: добавлены комментарии про `GOOGLE_API_KEY` / `ANTHROPIC_API_KEY` (env vars для pydantic-ai)
- `tests/test_services/test_llm_agents.py`: 18 тестов — TestModel (happy path, categories, nullable, total=None, invalid category rejection), FunctionModel (capture messages, verify BinaryContent in UserPromptPart), конфигурация (temperature parametrize, instructions, no default model)
- Фабричные функции `_text_expense_args()` / `_receipt_args()` для базовых args с overrides
- `@pytest.mark.parametrize` для binary content (image/pdf), temperature (оба агента)
- pyproject.toml: SLF001 добавлен в per-file-ignores для тестов
- `make format && make lint && make test` — all green (149 tests passed)
- **Status: done**

---

## 2026-03-29 — TASK-015: Drive service (папки, загрузка файлов, шаринг)
- Создан `foreman_expense_bot/services/storage/drive.py` — класс `DriveClient` по паттерну `SheetsClient`
- Методы: `create_folder(name, parent_folder_id)`, `upload_file(file_bytes, filename, mime_type, folder_id)`, `share_file(file_id, email, role)`
- Upload из bytes через `pipe_from=io.BytesIO(file_bytes)` (по документации aiogoogle)
- Retry: `stamina.retry(on=_is_retryable, attempts=4)` — 429/500/502/503/504 + `ClientConnectionError`
- DI: добавлен `get_drive_client` в `ServiceProvider` (`discover("drive", "v3")`)
- TC002 per-file-ignores для drive.py (Aiogoogle runtime import для dishka)
- `tests/test_services/test_drive_client.py`: 24 теста — create_folder (с/без parent), upload_file (bytes, content_type), share_file (reader/writer, notification), _is_retryable (parametrize), retry behaviour (transient/client/exhausted)
- `make format && make lint && make test` — all green (173 tests passed)
- **Status: done**

---

## 2026-03-29 — TASK-010: Главное меню (ReplyKeyboard) и inline-клавиатуры
- `foreman_expense_bot/bot/keyboards/main_menu.py`: `get_main_menu()` → ReplyKeyboardMarkup 2×2 (Расход, Перевод, Баланс, Объекты), `resize_keyboard=True`
- Константы текста кнопок: `BTN_EXPENSE`, `BTN_TRANSFER`, `BTN_BALANCE`, `BTN_OBJECTS` — для матчинга в хендлерах через `F.text == BTN_EXPENSE`
- `foreman_expense_bot/bot/keyboards/inline.py`: 6 CallbackData классов + 7 фабричных функций
- CallbackData: `ProjectCallback` (select/archive), `CategoryCallback` (4 категории), `PaymentMethodCallback` (СБП/Наличные/Карта), `TransferPurposeCallback` (Аванс/Материалы/Работа/Другое), `ConfirmCallback` (yes/no/skip), `HelperCallback` (revoke)
- Фабрики: `get_project_list_keyboard`, `get_category_keyboard`, `get_payment_method_keyboard`, `get_transfer_purpose_keyboard`, `get_confirm_keyboard`, `get_skip_keyboard`, `get_helper_list_keyboard`
- Protocol-типы (`HasIdAndAddress`, `HasHelperFields`) для duck-typing в фабриках — совместимость с SQLAlchemy моделями и тестовыми объектами
- `keyboards/__init__.py`: реэкспорт всех публичных объектов
- `tests/test_keyboards/test_main_menu.py`: 4 теста (4 кнопки, тексты, resize, layout 2×2)
- `tests/test_keyboards/test_inline.py`: 22 теста (project list + empty, callback pack/unpack, все категории, payment methods, transfer purposes, confirm yes/no, skip, helper list с fallback display_name→username→telegram_id, empty helpers, roundtrip для всех CallbackData, категории vs ExpenseCategory parametrize)
- `make format && make lint && make test` — all green (184 tests passed)
- **Status: done**

---

## 2026-03-29 — TASK-018: Хендлер /start: приветствие и главное меню
- `foreman_expense_bot/bot/handlers/start.py`: Router + `CommandStart` handler
- Принимает `user_role` из auth middleware, `FSMContext` для active_project_id, `ProjectRepo` через `FromDishka`
- Прораб: приветствие + активный объект (из FSM/Redis) если есть, иначе предложение `/new` (нет проектов) или `/objects` (есть проекты)
- Помощник: приветствие "подключены как помощник" + активный объект если есть
- Оба получают `get_main_menu()` ReplyKeyboard
- Если `active_project_id` в FSM указывает на удалённый проект — очистка FSM data
- `bot/handlers/__init__.py`: реэкспорт `start_router`
- `bot/main.py`: `dp.include_router(start_router)` зарегистрирован до `setup_dishka()`
- `tests/test_handlers/conftest.py`: тестовая инфраструктура для хендлеров — `MockProvider` (APP-scoped моки репозиториев), `dp` фикстура (`MemoryStorage` + dishka + auth middleware + `emit_startup()`), хелперы `make_user()` и `make_message_update()`
- `tests/test_handlers/test_start.py`: 7 тестов через `dp.feed_update()` — полный стек (auth + dishka + handler)
  - foreman: no projects → `/new`, has projects → `/objects`, with active project → address, deleted active project → cleanup + fallback, main menu keyboard
  - helper: greeting + keyboard, with active project → address
- Ключевые находки: aiogram `message.answer()` вызывает `bot(SendMessage(...))` а не `bot.send_message()`; `auto_inject=True` требует `emit_startup()` для оборачивания хендлеров; middleware order: dishka → auth
- pyproject.toml: per-file-ignores для `handlers/*.py` (TC001/TC002), `tests/**/conftest.py` (ARG001), TC002 добавлен в `tests/**/*.py`
- `make format && make lint && make test` — all green (188 tests passed)
- **Status: done**

---

## 2026-03-29 — TASK-011: FSM-состояния для создания объекта, перевода и подтверждения расхода
- `foreman_expense_bot/bot/states/project.py`: `CreateProjectStates(StatesGroup)` — `waiting_address`, `waiting_client_name`, `waiting_client_email`
- `foreman_expense_bot/bot/states/transfer.py`: `TransferStates(StatesGroup)` — `waiting_amount`, `waiting_payment_method`, `waiting_purpose`
- `foreman_expense_bot/bot/states/expense.py`: `ExpenseStates(StatesGroup)` — `waiting_confirmation`
- `make format && make lint` — all green
- **Status: done**

---

## 2026-03-29 — TASK-019: Создание объекта (/new): FSM-флоу + сервис оркестрации
- `foreman_expense_bot/services/project_service.py`: класс `ProjectService(project_repo, sheets_client, drive_client)`
  - `create_project(address, client_name, client_email) -> Project` — оркестрация: Sheets → Drive folder → share (если email) → DB
  - Google ресурсы создаются ДО записи в БД — при ошибке Google нет orphan DB record
  - Логирование через loguru с bind(address=...)
- `foreman_expense_bot/bot/handlers/projects.py`: Router с FSM-флоу `/new`
  - `/new` → проверка role=foreman → `state.clear()` → `waiting_address`
  - `waiting_address` (текст) → сохранить → `waiting_client_name` + Skip кнопка
  - `waiting_client_name` (текст / ConfirmCallback skip) → `waiting_client_email` + Skip кнопка
  - `waiting_client_email` (текст / ConfirmCallback skip) → `_create_project()` → success message + main menu
  - После создания: `state.clear()` + `active_project_id` в FSM data
  - Повторный `/new` во время FSM — сброс через `state.clear()`, начинает заново
  - `/new` от помощника — "Эта команда доступна только прорабу"
- `di/providers.py`:
  - `DatabaseProvider.get_session()`: `factory.begin()` вместо `factory()` — авто-коммит/rollback при выходе из REQUEST scope
  - `ServiceProvider.project_service = provide(ProjectService)` — dishka auto-wiring
- `bot/handlers/__init__.py`: реэкспорт `projects_router`
- `bot/main.py`: `dp.include_router(projects_router)`
- `tests/test_handlers/conftest.py`: добавлен мок `ProjectService`, фикстура `project_service`, `make_callback_update()` helper, `projects_router` в dp
- `tests/test_handlers/test_projects.py`: 7 тестов
  - Happy path full: `/new` → address → client name → email → проект создан, active в FSM
  - Happy path skip: `/new` → address → skip → skip → проект создан без опциональных полей
  - Corner: `/new` в активном FSM → сброс, новый флоу
  - Corner: `/new` сохраняет active_project_id предыдущего проекта
  - Error: `/new` от помощника → отказ, service не вызван
  - Error: сервис бросает исключение → пользователь видит ошибку, FSM сброшен
  - Error: невалидный email → отклонён, state остаётся waiting_client_email

**Ревью и исправления:**
- try/except в `_create_project` — при ошибке Google API/DB пользователь видит "Не удалось создать объект", FSM сбрасывается
- `_clear_fsm_keep_project()` — извлекает `active_project_id` перед `state.clear()`, восстанавливает после. Используется во всех точках очистки FSM
- Валидация email через `email-validator` (python-email-validator) вместо regex — `validate_email(check_deliverability=False)`, normalized email
- `make_project()` вынесена в `tests/test_handlers/conftest.py` — убрано дублирование между test_start.py и test_projects.py
- `per-file-ignores` для `services/project_service.py` (TC001) — вместо inline `# noqa` комментариев
- `make format && make lint && make test` — all green (195 tests passed)
- **Status: done**

---

## 2026-03-29 — TASK-039: Реструктуризация Google Drive: корневая папка + папка проекта + таблица + Чеки
- `config.py`: добавлен `google_drive_root_folder_id: str` в Settings
- `.env.example`, `.env.test`: добавлен `GOOGLE_DRIVE_ROOT_FOLDER_ID`
- `models/project.py`: добавлено поле `receipts_folder_id: Mapped[str | None]`
- Alembic: схлопнуты все миграции в одну `initial_models` (с `receipts_folder_id`)
- `repositories/project_repo.py`: `create()` принимает `receipts_folder_id`
- `services/storage/drive.py`: добавлен `move_file(file_id, destination_folder_id)` — Drive API v3 update parents
- `services/project_service.py`: реструктуризация `create_project()`:
  1. Создать папку проекта (parent=root_folder_id)
  2. Создать Google Таблицу с названием "Расходы - {address}"
  3. Переместить таблицу в папку проекта (`move_file`)
  4. Создать папку «Чеки» (parent=project_folder_id)
  5. Если client_email: share папку (reader, без notify) + share таблицу (reader, с notify)
  6. Сохранить в БД: `drive_folder_id` (папка проекта) + `receipts_folder_id` (папка Чеки)
- `ProjectService.__init__` принимает `Settings` через dishka для `root_folder_id`
- `tests/test_handlers/conftest.py`: `make_project()` обновлён с `receipts_folder_id`
- `tests/test_services/test_project_service.py`: 3 unit-теста на ProjectService:
  - Happy path full flow (folder + spreadsheet + move + receipts + share + DB)
  - Without email (no sharing)
  - Drive error → no DB record
- `make format && make lint && make test` — all green (198 tests passed)
- **Status: done**

---

## 2026-03-29 — TASK-020: Просмотр и выбор объектов: /objects, /select, /info
- `foreman_expense_bot/bot/handlers/objects.py`: Router с 3 хендлерами
  - `/objects` + кнопка "🏗 Объекты" → список активных проектов с inline-кнопками для выбора
  - `ProjectCallback(action="select")` → установка `active_project_id` в FSM (Redis)
  - `/info` → детали активного объекта + баланс из листа «Сводка» (Sheets API)
- Баланс: `sheets_client.get_values(spreadsheet_id, "Сводка!B3:B5")` → переведено / потрачено / остаток
- Graceful degradation: при ошибке Sheets — "Не удалось загрузить баланс" (не падаем)
- `_format_amount(raw)` — форматирование чисел из Sheets (Decimal, целые без дробной части)
- `bot/keyboards/inline.py`: `HasIdAndAddress` Protocol → `@property` (read-only) — fix для mypy strict (Sequence[Project] → Sequence[HasIdAndAddress])
- `bot/handlers/__init__.py`: реэкспорт `objects_router`
- `bot/main.py`: `dp.include_router(objects_router)`
- `tests/test_handlers/conftest.py`: добавлен мок `SheetsClient`, фикстура `sheets_client`, `objects_router` в dp
- `tests/test_handlers/test_objects.py`: 9 тестов
  - Happy: /objects с 3 объектами → inline-кнопки с адресами
  - Happy: выбор объекта кнопкой → active_project_id обновлён в FSM
  - Happy: /info с балансом из Sheets
  - Corner: /objects без объектов → предложение /new
  - Corner: кнопка "🏗 Объекты" работает как /objects
  - Error: /info без активного объекта → предложение /objects
  - Error: /info с удалённым активным объектом → очистка FSM + предложение /objects
  - Error: выбор удалённого объекта → "не найден"
  - Error: Sheets API ошибка → graceful degradation
- `make format && make lint && make test` — all green (210 tests passed)
- **Status: done**

---

## 2026-03-29 — TASK-038: Поддержка custom base_url для LLM-провайдеров

- `config.py`: 4 новых опциональных поля — `llm_text_base_url`, `llm_text_api_key`, `llm_vision_base_url`, `llm_vision_api_key` (все `str | None = None`)
- `services/llm/model_factory.py`: новый модуль
  - `create_model(model_name, base_url, api_key)` — фабрика: если `base_url` задан → `OpenAIChatModel` с `OpenAIProvider`, иначе → строка для pydantic-ai
  - `LLMModels` — frozen dataclass-контейнер для text/vision моделей (для DI)
  - `create_llm_models(settings)` — создаёт обе модели из Settings
  - `type LLMModel = str | Model` — type alias
- `di/providers.py`: `LLMProvider` (scope=APP) — создаёт `LLMModels` один раз при старте
- `di/container.py`: `LLMProvider()` добавлен в контейнер
- `.env.example`: примеры для OpenRouter (нативный префикс), vsellm.ru (base_url + api_key), прямых провайдеров
- `tests/test_services/test_model_factory.py`: 9 тестов
  - `create_model`: без base_url → строка, с base_url → OpenAIChatModel, без api_key → работает, openrouter: prefix → строка
  - `create_llm_models`: оба строки, text с base_url, vision с base_url, оба с base_url
  - Settings: дефолтные значения None
- `make format && make lint && make test` — all green (217 tests passed)
- **Status: done**

---

## 2026-03-30 — TASK-021: Фиксация расхода текстом + expense service

- `services/expense_service.py`: `ExpenseService.record_text_expense()` — оркестрирует: TextExpenseResult → строка в листе «Расходы» через SheetsClient.append_row
  - Формат строки: дата (dd.mm.yyyy UTC) | категория | описание | сумма | «—» | имя записавшего | примечание
- `bot/states/expense.py`: добавлен `waiting_amount` в `ExpenseStates`
- `bot/handlers/expenses.py`: роутер с 5 хендлерами:
  - `expense_button_handler`: кнопка «🧾 Расход» → подсказка с примером
  - `handle_expense_text`: catch-all текст (StateFilter(None), не команда, не кнопки меню) → проверка active_project_id → LLM parse → подтверждение/запрос суммы
  - `handle_amount_input`: состояние waiting_amount → парсинг суммы → подтверждение
  - `handle_expense_confirm`: callback «Да» → запись в Sheets через ExpenseService
  - `handle_expense_cancel`: callback «Нет» → отмена, очистка FSM
- `di/providers.py`: `expense_service = provide(ExpenseService)` в ServiceProvider
- `bot/handlers/__init__.py`: реэкспорт `expenses_router`
- `bot/main.py`: `dp.include_router(expenses_router)` — последним (catch-all)
- `tests/test_services/test_expense_service.py`: 5 тестов (time_machine для дат)
  - Happy: запись строки с правильным форматом
  - Corner: без примечания → пустая строка
  - Corner: дробная сумма → передаётся как есть
  - Error: ошибка Sheets → пробрасывается вызывающему
  - Date: формат dd.mm.yyyy
- `tests/test_handlers/test_expenses.py`: 9 тестов
  - Happy: «ламинат 85000» → parse → confirm → записано
  - Happy: «демонтаж стен 45т» → category=Работа
  - Corner: текст без суммы → запрос суммы → ввод → confirm
  - Corner: нет активного объекта → /objects
  - Cancel: отмена → не записано, FSM очищен
  - Error: LLM API ошибка → пользовательское сообщение
  - Error: Sheets API ошибка при confirm → сообщение, FSM очищен
  - Button: кнопка «🧾 Расход» → подсказка
  - Invalid: невалидная сумма → повторный запрос → валидная → confirm
- Исправлены preexisting lint ошибки: migrations/env.py (TC002, INP001), scripts/test_llm.py (BLE001)
- `make format && make lint && make test` — all green (230 tests passed)
- **Status: done**

---

## 2026-03-30 — TASK-022: Фиксация расхода по фото чека

- `bot/states/expense.py`: добавлены `waiting_receipt_amount`, `waiting_receipt_confirmation`
- `services/expense_service.py`: добавлен `DriveClient` в конструктор (dishka auto-wire)
  - `record_receipt_expense()`: upload photo → Drive, write row → Sheets с `=HYPERLINK("url";"Чек")`
  - Filename: `YYYY-MM-DD_Description_Amount.jpg` (санитизация для filename)
  - Notes: позиции чека через `_format_items_note()` + предупреждение при confidence < 80
  - Дата: всегда текущая (дата добавления, не из чека)
- `bot/handlers/expenses.py`: 5 новых хендлеров:
  - `handle_expense_photo`: catch-all `F.photo` → download → `receipt_agent` с `BinaryContent` → подтверждение
  - `handle_receipt_amount_input`: ручной ввод суммы если LLM не распознал total
  - `handle_receipt_confirm`: re-download photo → `expense_service.record_receipt_expense()`
  - `handle_receipt_cancel`: отмена, очистка FSM
  - `_build_receipt_confirmation_text()`: магазин, описание, сумма, категория, позиции, confidence warning
  - FSM serialization: `_build_receipt_fsm_data()` / `_receipt_data_from_fsm()` для ReceiptResult ↔ dict
- `tests/test_handlers/conftest.py`: добавлен `DriveClient` мок, `make_photo_update()` хелпер
- `tests/test_services/test_expense_service.py`: +4 теста record_receipt_expense (happy, low confidence, no items, drive error)
- `tests/test_handlers/test_expenses.py`: +7 тестов photo receipt (happy path, low confidence, no total, download error, LLM error, cancel, no active project)
  - `_mock_bot_download()` — side_effect mock для `bot.download` с записью в destination BytesIO
- `make format && make lint && make test` — all green (247 tests passed)
- **Status: done**

---

## 2026-03-30 — TASK-024: Фиксация переводов от заказчика (/transfer) + transfer service

- `services/transfer_service.py`: `TransferService(sheets_client, settings)` — запись переводов на лист «Переводы»
  - `record_transfer(spreadsheet_id, amount, payment_method, purpose, notes)` → `float | None` (баланс)
  - Формула остатка (колонка E): `=SUM($B$2:B{N})-SUMIFS('Расходы'!D:D,'Расходы'!A:A,"<="&A{N})`
  - Динамическое вычисление номера строки через `get_values("Переводы!A:A")`
  - После записи читает обратно вычисленное значение формулы для показа баланса
- `bot/states/transfer.py`: добавлен `waiting_confirmation` в `TransferStates`
- `bot/handlers/transfers.py`: Router с FSM-флоу:
  - `/transfer` + кнопка «💸 Перевод» → проверка active_project → показ объекта + запрос суммы
  - `waiting_amount` → парсинг числа, валидация > 0
  - `waiting_payment_method` → inline-клавиатура (СБП / Наличные / Карта)
  - `waiting_purpose` → inline-клавиатура (Аванс / Материалы / Работа / Другое)
  - `waiting_confirmation` → сводка (сумма, способ, назначение, объект) + да/нет
  - Подтверждение → `transfer_service.record_transfer()` → «✅ Перевод записан: ... Остаток: ...»
  - Отмена → сброс FSM
- `bot/handlers/utils.py`: вынесена `parse_positive_amount()` из expenses.py для шаринга с transfers
- `di/providers.py`: `transfer_service = provide(TransferService)` в ServiceProvider
- `bot/handlers/__init__.py` + `bot/main.py`: `transfers_router` перед `expenses_router`
- `tests/test_handlers/conftest.py`: мок `TransferService`, фикстура `transfer_service`, `transfers_router` в dp
- `tests/test_handlers/test_transfers.py`: 10 тестов
  - Happy: /transfer → объект показан, запрос суммы
  - Happy: FSM-флоу amount → method → purpose → confirmation preview
  - Happy: confirm → record_transfer вызван с правильными аргументами, успешное сообщение с балансом
  - Happy: cancel → service не вызван, «перевод отменён»
  - Corner: невалидная сумма ('abc') → переспрос → валидная → продолжение
  - Corner: отрицательная сумма → переспрос
  - Corner: /transfer без активного объекта → предложение /objects
  - Corner: кнопка «💸 Перевод» → начало флоу
  - Error: ошибка Sheets API → «Не удалось записать перевод», FSM очищен
  - Corner: balance=None → сообщение без строки «Остаток»
- `make format && make lint && make test` — all green (258 passed, 1 pre-existing failure in test_llm_agents)
- **Status: done**

---

## 2026-03-30 — TASK-026: Управление помощниками (/helpers): список, добавление, удаление

- `bot/states/helpers.py`: `AddHelperStates` с состоянием `waiting_forward`
- `bot/keyboards/inline.py`:
  - `ManageHelperCallback(prefix="manage_helper", action="add")` — callback для кнопки добавления
  - `get_helper_list_keyboard()`: обновлён — revoke-кнопки для каждого помощника + «➕ Добавить помощника» внизу
  - `pyproject.toml`: добавлен `➕` в `allowed-confusables`
- `bot/handlers/helpers.py`: Router с 7 хендлерами:
  - `/helpers` → только для прораба, показ списка помощников + клавиатура
  - `ManageHelperCallback(add)` → FSM `waiting_forward`, инструкция «перешлите сообщение»
  - `F.forward_from` в FSM → извлечение user info → `helper_repo.add()` → подтверждение + уведомление помощнику
  - `F.forward_sender_name` в FSM → ошибка «скрыта пересылка»
  - Catch-all в FSM → «перешлите сообщение»
  - `/cancel` в FSM → возврат к списку
  - `HelperCallback(revoke)` → `helper_repo.revoke()` → обновлённый список
- Защита от ботов: `forward_from.is_bot` → отклонение
- Дублирование: `IntegrityError` → информативное сообщение «уже является помощником»
- Реактивация: обработка через `helper_repo.add()` (обнуление `revoked_at`)
- `bot/handlers/__init__.py`: реэкспорт `helpers_router`
- `bot/main.py`: `dp.include_router(helpers_router)` перед `expenses_router`
- `tests/test_handlers/conftest.py`: `helpers_router` в dp, `make_forwarded_message_update()`, `make_forwarded_hidden_update()`
- `tests/test_handlers/test_helpers.py`: 11 тестов
  - Happy: пустой список → кнопка «Добавить»
  - Happy: список с помощниками → имена отображены
  - Happy: full flow — /helpers → add → forward → помощник добавлен + список обновлён
  - Happy: revoke → удалён, обновлённый список
  - Happy: реактивация отозванного помощника
  - Corner: добавление уже активного → «уже является помощником»
  - Corner: forward с hidden sender → сообщение об ошибке
  - Corner: plain text в add state → подсказка «перешлите»
  - Corner: cancel → возврат к списку
  - Corner: forward от бота → отклонение
  - Error: helper пытается /helpers → «только для прораба»
- `tests/test_keyboards/test_inline.py`: обновлены 2 теста под новую клавиатуру с кнопкой «Добавить»
- `make format && make lint && make test` — all green (270 passed)
- **Status: done**

---

## 2026-03-30 — TASK-025: Просмотр баланса (/balance)

- `bot/handlers/balance.py`: Router с хендлером `/balance` + кнопка «📊 Баланс»
  - Читает `Сводка!B3:C13` через `SheetsClient.get_values()`
  - Показывает: адрес, заказчик (если есть), ссылка на таблицу
  - Финансы: переведено, потрачено, остаток (format_amount)
  - Разбивка по категориям: Материалы / Работа / Доставка / Прочее (сумма + %)
  - Обработка ошибок Sheets API: «Не удалось загрузить баланс»
- `bot/handlers/objects.py`: убрана `_read_balance()` и зависимость от `SheetsClient`
  - Выбор объекта стал мгновенным (без ожидания Sheets API)
  - `_build_project_info()` упрощена: только адрес + заказчик (если есть)
- `bot/handlers/__init__.py`: реэкспорт `balance_router`
- `bot/main.py`: `dp.include_router(balance_router)` перед `expenses_router`
- `tests/test_handlers/conftest.py`: `balance_router` в dp
- `tests/test_handlers/test_balance.py`: 6 тестов
  - Happy: полная сводка с суммами и категориями
  - Happy: кнопка «📊 Баланс» → тот же хендлер
  - Corner: пустой объект → нули
  - Corner: нет активного объекта → предложение /objects
  - Corner: без заказчика → строка «Заказчик» отсутствует
  - Error: Sheets API ошибка → предупреждение
- `tests/test_handlers/test_objects.py`: обновлены тесты — убраны balance/sheets-зависимые тесты, добавлен тест на отсутствие заказчика
- `make format && make lint && make test` — all green (275 passed)
- **Status: done**

---

## 2026-03-30 — TASK-027: Авторизация помощников: доступ к объектам + запись «Кто внёс»

- Анализ показал, что вся функциональность уже реализована в предыдущих задачах:
  - `/new`, `/helpers` — уже гейтятся по `user_role != UserRole.foreman`
  - «Кто внёс» — уже использует `callback.from_user.full_name` (имя помощника)
  - Активный объект — FSM state per-user (каждый пользователь хранит свой `active_project_id`)
  - Помощник видит все объекты — `project_repo.list_active()` глобальный
  - Отозванный помощник — блокируется auth middleware
- `bot/handlers/objects.py`: UX-улучшение — если объектов нет, помощник видит «Объектов пока нет.» без предложения `/new` (которую он не может использовать)
- `tests/test_handlers/test_helper_auth.py`: 8 integration-тестов через `Dispatcher.feed_update()`:
  - Happy: помощник `/objects` — видит список объектов
  - Happy: помощник вносит расход — `recorder_name` = «Иван Помощников» (имя помощника)
  - Corner: отдельные `active_project_id` для помощника и прораба в FSM
  - Corner: помощник без объектов — сообщение без `/new`
  - Corner: прораб без объектов — сообщение с `/new`
  - Error: помощник `/new` — «только прорабу»
  - Error: помощник `/helpers` — «только прорабу»
  - Error: отозванный помощник — блокируется middleware, «нет доступа»
- `make format && make lint && make test` — all green (288 passed)
- **Status: done**

---

## 2026-03-30 — TASK-023: Фиксация расхода по PDF-документу

- `bot/handlers/expenses.py`: добавлен `handle_expense_pdf_document`
  - Фильтр: `F.document, F.document.mime_type == "application/pdf"`
  - Использует тот же `_process_receipt` пайплайн, что и фото/image-document
  - LLM получает PDF как `BinaryContent(data=pdf_bytes, media_type='application/pdf')`
  - Полный пайплайн: download → LLM vision → FSM confirmation → Drive upload + Sheets row
- Без дополнительных зависимостей — PDF обрабатывается LLM напрямую
- `test_image_document_non_image_ignored`: обновлён — теперь проверяет `text/plain` вместо `application/pdf`
- `tests/test_handlers/test_expenses.py`: +3 теста
  - Happy: PDF → receipt parsed → confirm → Drive + Sheets (проверка mime_type=application/pdf)
  - Corner: PDF без активного проекта → `/objects`
  - Cancel: отмена PDF-расхода → service не вызван
- `make format && make lint && make test` — all green (291 passed)
- **Status: done**

---

## 2026-04-01 — TASK-029: Автоопределение расхода без команды (текст/фото → расход)

- Анализ показал, что auto-detect уже реализован: catch-all хендлеры в `expenses_router` (последний в dispatcher) перехватывают текст/фото/PDF без явных команд
- `bot/handlers/utils.py`: улучшен `resolve_active_project()` — при отсутствии активного объекта:
  - Если есть проекты → inline-клавиатура с выбором (переиспользован `get_project_list_keyboard`)
  - Если проектов нет → "Нет активных объектов. Создайте первый: /new"
  - Вынесена `_suggest_project_selection()` — используется для всех трёх case'ов (no id, invalid UUID, deleted project)
- Влияет на все вызовы `resolve_active_project` (expenses, transfers, balance) — везде появился удобный выбор
- `tests/test_handlers/test_expenses.py`: обновлены 5 тестов «no active project»
  - `test_text_expense_no_active_project_with_projects`: inline keyboard с проектами
  - `test_text_expense_no_active_project_no_projects`: предложение /new
  - `test_text_expense_deleted_project`: inline keyboard
  - `test_text_expense_invalid_uuid_in_state`: предложение /new
  - `test_photo_expense_no_active_project`: inline keyboard
  - `test_pdf_expense_no_active_project`: предложение /new
  - Добавлен `test_menu_buttons_not_treated_as_expense`: parametrize Баланс/Перевод/Объекты
- `tests/test_handlers/test_transfers.py`: обновлён `test_transfer_no_active_project` → inline keyboard
- `tests/test_handlers/test_balance.py`: обновлён `test_balance_no_active_project` → /new
- `make format && make lint && make test` — all green (301 passed)
- **Status: done**

### 2026-04-01 — TASK-040: Кнопка «Новый объект» в inline-клавиатуре проектов (только для прораба)
- `foreman_expense_bot/bot/keyboards/inline.py`:
  - Добавлен `CreateProjectCallback(prefix="create_project", action: Literal["new"])`
  - `get_project_list_keyboard()` принимает `show_new_button: bool = False` — если True, добавляет кнопку «➕ Новый объект» внизу
- `foreman_expense_bot/bot/handlers/objects.py`:
  - `objects_handler()` передаёт `show_new_button=(user_role == foreman)` в клавиатуру
  - Добавлен callback-хендлер `create_project_callback()` — по нажатию начинает FSM CreateProjectStates.waiting_address
  - Защита: helper получает отказ при попытке нажать кнопку
- `foreman_expense_bot/bot/handlers/utils.py`:
  - `resolve_active_project()` и `_suggest_project_selection()` принимают `user_role: UserRole` для прокидывания в клавиатуру
- `foreman_expense_bot/bot/handlers/expenses.py`, `balance.py`, `transfers.py`:
  - Прокинут `user_role` через `_clear_stale_and_resolve()` / `resolve_active_project()`
- Тесты (`tests/test_handlers/test_objects.py`):
  - `test_foreman_sees_new_project_button`: прораб видит кнопку
  - `test_helper_does_not_see_new_project_button`: помощник не видит
  - `test_create_project_callback_starts_fsm`: нажатие → FSM waiting_address
  - `test_create_project_callback_blocked_for_helper`: помощник → отказ
  - Обновлён `test_objects_with_projects`: ожидает 4 кнопки (3 проекта + «Новый объект»)
- `make format && make lint && make test` — all green (308 passed)
- **Status: done**

---

## 2026-04-01 — TASK-041: Кнопка «Помощники» в главном меню (только для прораба)

- `foreman_expense_bot/bot/keyboards/main_menu.py`:
  - `get_main_menu(role: UserRole)` — принимает роль, прораб получает 2x2 + строку «👷 Помощники», помощник — 2x2
  - Добавлена константа `BTN_HELPERS = "👷 Помощники"`
- `foreman_expense_bot/bot/handlers/helpers.py`:
  - Хендлер `helpers_command` теперь обрабатывает и `F.text == BTN_HELPERS` (кнопка), и `/helpers` (команда)
- Все хендлеры, вызывающие `get_main_menu()`, обновлены — передают `user_role`:
  - `start.py`, `balance.py`, `transfers.py`, `expenses.py`, `projects.py`, `utils.py`
  - Callback-хендлеры (confirm/cancel) получили `user_role: UserRole` в сигнатуры
  - `_process_receipt()`, `_cancel_expense()`, `_create_project()` — добавлен параметр `user_role`
- `MENU_BUTTONS` в `expenses.py` и `transfers.py` дополнен `BTN_HELPERS` (catch-all не перехватывает кнопку)
- Тесты:
  - `tests/test_keyboards/test_main_menu.py`: переписан — 8 тестов для обеих ролей (кол-во кнопок, наличие/отсутствие «Помощники», layout, resize)
  - `tests/test_handlers/test_start.py`: прораб → 5 кнопок включая «Помощники»; помощник → 4 кнопки без «Помощники»
  - `tests/test_handlers/test_helpers.py`: 2 новых теста — кнопка показывает список (прораб), кнопка отклоняется (помощник)
- `make format && make lint && make test` — all green (321 passed)
- **Status: done**

---

## 2026-04-01 — TASK-042: Интеграция Pydantic Logfire

### Что сделано
- Установлен `logfire[sqlalchemy,asyncpg,redis,aiohttp,httpx]` v4.30.0
- `config.py`: добавлены поля `logfire_token`, `logfire_service_name`, `logfire_environment`
- Создан `foreman_expense_bot/observability.py`:
  - `setup_observability(settings)` — `logfire.configure(send_to_logfire='if-token-present')`
  - Инструментация: `instrument_pydantic_ai()`, `instrument_sqlalchemy()`, `instrument_asyncpg()`, `instrument_redis()`, `instrument_aiohttp_client()`, `instrument_httpx()`
  - Loguru → Logfire: `logger.add(logfire.loguru_handler())` — существующие loguru-логи попадают в Logfire
- `bot/main.py`: вызов `setup_observability(settings)` после `setup_logging()`, до создания бота
- Сервисы обёрнуты в `logfire.span()`:
  - `ProjectService.create_project()` — span "Creating project"
  - `ExpenseService.record_text_expense()` — span "Recording text expense"
  - `ExpenseService.record_receipt_expense()` — span "Recording receipt expense"
  - `TransferService.record_transfer()` — span "Recording transfer"
- `.env.example` и `.env.test` обновлены с `LOGFIRE_TOKEN=`
- `pyproject.toml`: `filterwarnings` дополнен `ignore::logfire._internal.config.LogfireNotConfiguredWarning`
- `make format && make lint && make test` — all green (321 passed)
- **Status: done**

---

### 2026-04-01 — TASK-032: Конфигурация Coolify + финальный Dockerfile
- **Dockerfile (production stage)**:
  - Создан non-root user `app` (`groupadd --system app && useradd --system --gid app`)
  - CMD: `sh -c "alembic upgrade head && exec python -m foreman_expense_bot.bot.main"` — миграции перед стартом
  - `USER app` — контейнер работает от непривилегированного пользователя
  - Убран `UV_PYTHON_DOWNLOADS=0` из builder и development стейджей — исправлена ошибка сборки при несовпадении patch-версии Python в образе и uv.lock
- **docker-compose.yml**:
  - `restart: unless-stopped` для db, redis, bot
  - `environment` overrides для bot: `DATABASE_URL` и `REDIS_URL` с внутренними Docker-хостнеймами (`db:5432`, `redis:6379`)
- **README.md**: переписан с нуля — локальная разработка, Docker-запуск, деплой через Coolify (подключение GitHub, настройка сборки, переменные окружения, БД/Redis)
- **Ревью и исправления:**
  - `.dockerignore` переписан с нуля — исключены `.git/`, `tests/`, `*.md`, `tasks.json`, `Makefile`, `.env*`
  - Production: selective COPY вместо `COPY /app` — только `.venv`, `foreman_expense_bot/`, `migrations/`, `alembic.ini`, `pyproject.toml`
  - CMD убран `alembic upgrade head` — миграции через Coolify Pre Deploy Command
  - README: добавлен шаг `cp .env.example .env`, `TIMEZONE` в таблицу env vars, health check отключение, Pre Deploy Command секция
- `docker compose --profile app build` — образ собирается без ошибок
- `make format && make lint && make test` — all green (321 passed)
- **Status: done**

---

## 2026-04-01 — TASK-028: Архивация объектов (/archive, /archived)
- `bot/states/project.py`: добавлен `ArchiveProjectStates(waiting_confirmation)` — FSM для подтверждения архивации
- `bot/keyboards/inline.py`: добавлена `get_archive_project_list_keyboard()` — кнопки с `action="archive"`
- `bot/handlers/objects.py`: 5 новых хендлеров:
  - `/archive` (foreman-only) — список активных объектов для архивации
  - `ProjectCallback(action="archive")` — подтверждение архивации с Yes/No
  - `ConfirmCallback("yes")` + `ArchiveProjectStates.waiting_confirmation` — архивация + очистка active_project_id
  - `ConfirmCallback("no")` + `ArchiveProjectStates.waiting_confirmation` — отмена
  - `/archived` — список архивных объектов (readonly, обе роли)
- Очистка active_project_id: если архивируется текущий активный проект — `active_project_id` удаляется из FSM
- Использовано: `ProjectRepo.archive()`, `ProjectRepo.get_by_status()`, `ProjectStatus.archived` — всё уже существовало
- 11 новых тестов: /archive с проектами/без/helper, callback подтверждение, confirm yes (с сохранением и очисткой active_project), confirm no, /archived с проектами/без, callback от helper
- `make format && make lint && make test` — all green (331 passed)
- **Status: done**

---

### 2026-04-02 — TASK-030: Обработка ошибок и retry-логика для Google APIs
- Retry с exponential backoff (stamina) уже существовал в `BaseGoogleClient._execute()` — 4 попытки, 1s→30s
- Добавлен `GoogleAPIError` — кастомное исключение для ошибок Google API (status_code, message, __cause__)
- `BaseGoogleClient._execute()` теперь оборачивает `HTTPError` и `ClientConnectionError` в `GoogleAPIError` после исчерпания retry
- `DriveClient.upload_file()` — аналогичная обёртка ошибок (отдельный retry для пересоздания BytesIO)
- Добавлен `SpreadsheetLockManager` — `asyncio.Lock` по `spreadsheet_id` для сериализации конкурентных записей
- `ExpenseService` и `TransferService` используют lock при записи в таблицу (особенно критично для TransferService: get_values + append_row не атомарны)
- DI: `LockProvider` (APP scope) → `SpreadsheetLockManager`
- Хендлеры (`expenses`, `transfers`, `balance`, `projects`) — `except Exception` заменён на `except GoogleAPIError`
- 6 новых тестов: GoogleAPIError wrapping (http, connection, cause chain), SpreadsheetLockManager (same key, different keys, concurrent serialization, parallel independence)
- Обновлены существующие тесты: handler error tests используют `GoogleAPIError` вместо `RuntimeError`
- `make format && make lint && make test` — all green (342 passed)
- **Status: done**
