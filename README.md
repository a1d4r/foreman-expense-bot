# Foreman Expense Bot

Telegram-бот для учёта расходов прораба. Прораб отправляет текст/фото чека/PDF — бот распознаёт, категоризирует и записывает в Google Таблицу объекта.

## Локальная разработка

```bash
# Инфраструктура (PostgreSQL + Redis)
docker compose --profile infra up -d

# Установка зависимостей
make install

# Конфигурация — заполнить переменные окружения
cp .env.example .env

# Миграции
uv run alembic upgrade head

# Запуск бота
uv run python -m foreman_expense_bot.bot.main
```

## Команды разработки

```bash
make format                        # Форматирование (ruff format + ruff check --fix-only)
make lint                          # Линтинг (ruff check + ruff format --check + mypy + deptry)
make test                          # Тесты (pytest + coverage)

uv run alembic revision --autogenerate -m "description"  # Новая миграция
uv run alembic upgrade head                              # Применить миграции
```

## Локальный запуск через Docker

```bash
# Собрать и запустить бот + БД + Redis
docker compose --profile app up -d --build
```

Bot-сервис автоматически:
1. Ждёт готовности PostgreSQL и Redis (healthcheck)
2. Запускает бота

Миграции запускать отдельно перед стартом: `docker compose exec bot alembic upgrade head`.

Переменные `DATABASE_URL` и `REDIS_URL` переопределяются в `docker-compose.yml` для внутренней Docker-сети. Остальные переменные берутся из `.env` (см. `.env.example`).

## Деплой через Coolify

### 1. Подключение репозитория

- В Coolify создать новое приложение (Application)
- Источник: GitHub — выбрать репозиторий `foreman-expense-bot`
- Branch: `main`
- Build Pack: **Dockerfile**
- Dockerfile Location: `/Dockerfile` (по умолчанию)

### 2. Настройка сборки

- Docker Build Target: **production**
- Health Check: отключить (бот использует long polling, входящий HTTP-порт отсутствует)

### 3. Переменные окружения

В разделе Environment Variables добавить все переменные из `.env.example`:

| Переменная | Описание |
|---|---|
| `BOT_TOKEN` | Telegram Bot API token |
| `DATABASE_URL` | `postgresql+asyncpg://user:pass@host:5432/db` |
| `REDIS_URL` | `redis://host:6379/0` |
| `GOOGLE_CLIENT_ID` | OAuth2 Desktop app client ID |
| `GOOGLE_CLIENT_SECRET` | OAuth2 client secret |
| `GOOGLE_REFRESH_TOKEN` | Refresh token (через `scripts/google_oauth.py`) |
| `GOOGLE_DRIVE_ROOT_FOLDER_ID` | ID корневой папки Google Drive |
| `LLM_VISION_MODEL` | Модель для фото/PDF (`openai/gpt-4.1-mini`) |
| `LLM_VISION_BASE_URL` | Base URL прокси для vision-модели |
| `LLM_VISION_API_KEY` | API-ключ для vision-модели |
| `LLM_TEXT_MODEL` | Модель для текста (`openai/gpt-4.1-nano`) |
| `LLM_TEXT_BASE_URL` | Base URL прокси для текстовой модели |
| `LLM_TEXT_API_KEY` | API-ключ для текстовой модели |
| `FOREMAN_TELEGRAM_IDS` | JSON-массив Telegram ID прорабов |
| `LOG_LEVEL` | Уровень логирования (`INFO`) |
| `LOG_FORMAT` | Формат логов (`json` для production) |
| `TIMEZONE` | Часовой пояс для дат (`Europe/Moscow`) |
| `LOGFIRE_TOKEN` | Токен Pydantic Logfire (опционально) |
| `LOGFIRE_SERVICE_NAME` | Имя сервиса в Logfire |
| `LOGFIRE_ENVIRONMENT` | Окружение (`production`) |

### 4. База данных и Redis

PostgreSQL и Redis можно развернуть:
- Как отдельные сервисы в Coolify
- Как внешние managed-сервисы

`DATABASE_URL` и `REDIS_URL` должны указывать на доступные из контейнера хосты.

### 5. Pre Deploy Command

В настройках приложения Coolify задать Pre Deploy Command:

```
alembic upgrade head
```

Миграции выполнятся перед стартом контейнера при каждом деплое.

### 6. Деплой

При каждом пуше в `main` Coolify автоматически:
1. Собирает Docker-образ (multi-stage: builder -> production)
2. Выполняет Pre Deploy Command (миграции)
3. Запускает контейнер с ботом
