# PRD: Telegram-бот для учёта расходов прораба

**Версия:** 1.5
**Дата:** 28 марта 2026
**Статус:** Черновик (обновлён: OAuth2 вместо Service Account)

---

## 1. Обзор продукта и цели

### 1.1 Проблема

Прораб, ведущий одновременно 10–20 строительных/ремонтных объектов, тратит значительное время на ручной учёт расходов. Чеки теряются, расходы забываются, а заказчики не имеют прозрачного доступа к финансовой информации по своему объекту. Существующие решения (1С, Excel) слишком сложны для полевой работы — прорабу нужно записать расход «на ходу», не открывая ноутбук.

### 1.2 Решение

Telegram-бот, который позволяет прорабу фиксировать расходы минимальным количеством действий: отправить фото чека, PDF или текстовое сообщение. Бот автоматически распознаёт данные, категоризирует расход и записывает его в Google Таблицу объекта. Каждый объект имеет свою таблицу, доступную для просмотра заказчику.

### 1.3 Ключевые принципы

- **Минимум действий для прораба** — отправил чек или текст, бот сам разберётся
- **Одна точка входа** — один Telegram-бот для всех объектов (вместо отдельных чатов)
- **Прозрачность для заказчика** — автоматический доступ к таблице объекта
- **Привычный формат данных** — Google Sheets, которые можно править руками

### 1.4 Целевые метрики

| Метрика | Цель |
|---------|------|
| Время фиксации расхода (текст) | < 10 секунд |
| Время фиксации расхода (фото чека) | < 30 секунд (включая распознавание) |
| Точность распознавания чеков | > 90% (магазин, сумма, позиции) |
| Одновременных объектов | 10–30 |

---

## 2. Целевая аудитория

### 2.1 Основной пользователь: Прораб

- **Профиль:** Руководитель ремонтных/строительных работ, ведёт 10–20 объектов одновременно
- **Технический уровень:** Уверенный пользователь Telegram, привык к мессенджерам. Не готов работать со сложными приложениями или интерфейсами
- **Контекст использования:** На объекте, в магазине, в машине — всегда с телефона
- **Мотивация:** Не терять чеки, быстро показать заказчику на что потрачены деньги, видеть баланс по объекту
- **Авторизация:** Белый список Telegram ID

### 2.2 Второстепенный пользователь: Помощник прораба

- **Профиль:** Работник прораба, которому поручено закупать материалы
- **Возможности:** Те же, что у прораба, в рамках всех объектов
- **Ограничения:** Не может создавать/удалять объекты, не может управлять помощниками
- **Авторизация:** Добавляется прорабом через `/helpers`.

### 2.3 Косвенный пользователь: Заказчик

- **Профиль:** Клиент прораба, заказавший ремонт/строительство
- **Взаимодействие:** Не использует бота, но получает доступ к Google Таблице объекта (view-only) для контроля расходов

---

## 3. Основные функции и функциональность

### 3.1 Онбординг и регистрация

**Описание:** Прораб запускает бота командой `/start`, бот сразу готов к работе. 

**Acceptance Criteria:**
- `/start` приветствует и показывает главное меню с объектами
- Если нет объектов — предлагает создать первый
- Не требуется ввод email, телефона или другой регистрации
- Не создаёт записей в БД — прораб определяется из конфига

**Техническая реализация:**
- Доступ: `FOREMAN_TELEGRAM_IDS` (полный доступ) + таблица `helpers` (помощники). Две роли: `foreman` и `helper`
- Состояние диалога (FSM) хранится в Redis

### 3.2 Управление объектами

#### 3.2.1 Создание объекта

**Команда:** `/new` или кнопка «Новый объект»

**Сценарий взаимодействия:**
```
Прораб: /new
Бот: Введите адрес объекта:
Прораб: ул. Ленина, 10
Бот: Введите имя заказчика (необязательно):
Прораб: Иванов Пётр
Бот: Введите email заказчика для доступа к таблице (необязательно, можно добавить позже):
Прораб: ivanov@gmail.com
Бот: ✅ Объект создан!
     📍 ул. Ленина, 10
     📊 Таблица: [ссылка]
     Заказчику (ivanov@gmail.com) отправлен доступ на просмотр.
     Объект выбран как активный.
```

**Acceptance Criteria:**
- Бот запрашивает: адрес (обязательно), имя заказчика (опционально), email заказчика (опционально)
- После создания объекта автоматически создаётся Google Таблица с листами: «Расходы», «Переводы», «Сводка»
- Таблица расшаривается прорабу (edit) по email (если указан) или по ссылке
- Таблица расшаривается заказчику (view-only) если указан email
- Объект автоматически становится «активным» (текущим)

**Данные, сохраняемые в PostgreSQL:**

| Поле | Тип | Описание |
|------|-----|----------|
| id | UUID | PK |
| address | TEXT | Адрес объекта |
| client_name | TEXT, nullable | Имя заказчика |
| client_email | TEXT, nullable | Email заказчика |
| spreadsheet_id | TEXT | ID Google Таблицы |
| spreadsheet_url | TEXT | Ссылка на таблицу |
| status | ENUM | active / archived |
| created_at | TIMESTAMP | Дата создания |

#### 3.2.2 Просмотр списка объектов

**Команда:** `/objects` или кнопка «Мои объекты»

**Acceptance Criteria:**
- Бот отображает список активных объектов с номерами
- Для каждого объекта показывается: адрес, имя заказчика, краткая сводка (переведено / потрачено / остаток)
- Можно выбрать объект из списка (inline-кнопки)
- Архивные объекты скрыты, но доступны через `/archive`

#### 3.2.3 Информация об объекте

**Команда:** `/info` (для активного объекта) или выбор из списка

**Acceptance Criteria:**
- Бот показывает: адрес, заказчик, ссылку на Google Таблицу
- Финансовая сводка: всего переведено, всего потрачено, остаток
- Разбивка по категориям: Материалы / Работа / Доставка / Прочее

#### 3.2.4 Выбор активного объекта

**Команда:** `/select` или inline-кнопки при просмотре списка

**Acceptance Criteria:**
- Прораб может выбрать один объект как «активный»
- Все последующие расходы/переводы записываются в активный объект
- Бот показывает название активного объекта в подтверждении каждого расхода
- При входе в бот — показывается текущий активный объект

### 3.3 Фиксация расходов

#### 3.3.1 Расход текстом

**Описание:** Прораб отправляет текстовое сообщение в свободной форме, бот извлекает данные.

**Примеры входных сообщений:**
```
ламинат 85000
вывоз мусора 2000 рублей
Леруа Мерлен плитка 45000р
демонтаж стен 45т
доставка 3500
```

**Алгоритм обработки:**
1. Проверить, что выбран активный объект (если нет — предложить выбрать)
2. Отправить текст в pydantic-ai агент `text_expense_agent` для структурированного извлечения данных
3. Агент возвращает валидированный объект `TextExpenseResult` (Pydantic-модель)
4. Записать в Google Таблицу лист «Расходы»
5. Подтвердить пользователю

**Acceptance Criteria:**
- Бот понимает суммы в форматах: `85000`, `85 000`, `85000р`, `85000 рублей`, `85т`, `85 т.р.`
- Бот автоматически определяет категорию (Материалы / Работа / Доставка / Прочее)
- Если сумма не распознана — бот просит уточнить
- Дата = текущая дата, если не указана явно
- Подтверждение содержит: описание, сумму, категорию, объект

**Формат записи в Google Sheets (лист «Расходы»):**

| Колонка | Название | Тип | Пример |
|---------|----------|-----|--------|
| A | Дата | ДД.ММ.ГГГГ | 16.10.2025 |
| B | Категория | Текст | Материалы |
| C | Поставщик/Описание | Текст | Лемана ПРО - ламинат |
| D | Сумма | Число | 85000 |
| E | Чек | Текст | — |
| F | Кто внёс | Текст | Прораб / Помощник (имя) |
| G | Примечание | Текст | Ламинат для спальни |

**Правила определения категорий:**

| Категория | Ключевые слова / контекст |
|-----------|--------------------------|
| Материалы | ламинат, плитка, краска, обои, цемент, гипсокартон, двери, окна; магазины: Лемана, Леруа Мерлен, ОБИ, Касторама, Максидом, СЭМ; слова: купил, закупка, материал |
| Работа | демонтаж, монтаж, штукатурка, стяжка, установка, покраска; бригада, рабочие, мастер; слова: работа, услуги, сделали |
| Доставка | доставка, привезли, транспорт, газель, перевозка |
| Прочее | всё, что не подходит под другие категории |

#### 3.3.2 Расход по фото чека

**Описание:** Прораб отправляет фото чека, бот распознаёт данные через pydantic-ai агент с vision-моделью.

**Алгоритм обработки:**
1. Проверить, что выбран активный объект
2. Скачать изображение из Telegram
3. Отправить в pydantic-ai агент `receipt_agent` вместе с изображением через `BinaryContent`:
   ```python
   result = await receipt_agent.run([
       RECEIPT_PROMPT,
       BinaryContent(data=image_bytes, media_type='image/jpeg'),
   ])
   ```
4. Агент возвращает валидированный объект `ReceiptResult` (Pydantic-модель):
   ```python
   class ReceiptItem(BaseModel):
       name: str
       quantity: float | None = None
       unit_price: float | None = None
       total_price: float | None = None

   class ReceiptResult(BaseModel):
       store: str | None = None
       description: str = Field(description="Краткое описание: магазин + тип товаров/услуг, напр. 'Леруа Мерлен - сантехника'")
       date: str | None = None
       total: float
       category: Literal["Материалы", "Работа", "Доставка", "Прочее"]
       items: list[ReceiptItem] = []
       confidence: int = Field(ge=0, le=100)
   ```
5. Записать в Google Таблицу
6. Подтвердить с детализацией позиций

**Acceptance Criteria:**
- Бот извлекает: название магазина, дату, общую сумму, список позиций с ценами
- Детализация позиций записывается в колонку «Примечание»
- В колонке «Чек» указывается «Фото от ДД.ММ»
- Если распознавание неуверенное (< 80% confidence) — бот помечает запись и просит проверить
- Поддерживаются: фото чеков, скриншоты переводов

#### 3.3.3 Расход по PDF

**Описание:** Прораб отправляет PDF-документ (счёт, накладная), бот отправляет его в тот же pydantic-ai агент `receipt_agent` через `BinaryContent`.

**Алгоритм обработки:**
1. Проверить, что выбран активный объект
2. Скачать PDF из Telegram
3. Отправить PDF в pydantic-ai агент через `BinaryContent`:
   ```python
   result = await receipt_agent.run([
       RECEIPT_PROMPT,
       BinaryContent(data=pdf_bytes, media_type='application/pdf'),
   ])
   ```
4. Агент возвращает тот же валидированный объект `ReceiptResult`, что и для фото чека
5. Записать в Google Таблицу
6. Подтвердить

**Acceptance Criteria:**
- PDF обрабатывается тем же агентом и пайплайном, что и фото чека
- Поддерживаются как текстовые PDF, так и сканы (LLM Vision справляется с обоими)
- В колонке «Чек» указывается «PDF от ДД.ММ»
- Используются те же инструкции агента (см. Приложение A.2)

**Technical Considerations:**
- Pydantic AI поддерживает передачу PDF через `BinaryContent(data=..., media_type='application/pdf')` для всех провайдеров с vision (Claude, GPT-4o, Gemini)
- Не нужен отдельный PDF-парсер (pdfplumber) — LLM делает всё сам
- Если PDF многостраничный (> 5 страниц), отправлять только первые 5 страниц для экономии токенов

### 3.4 Фиксация переводов от заказчика

**Команда:** `/transfer` или кнопка «Перевод»

**Сценарий взаимодействия:**
```
Прораб: /transfer
Бот: Текущий объект: ул. Ленина, 10
     Введите сумму перевода:
Прораб: 600000
Бот: Способ оплаты?
     [Перевод СБП] [Наличные] [Карта]
Прораб: [Наличные]
Бот: Назначение?
     [Аванс] [Материалы] [Работа] [Другое]
Прораб: [Аванс]
Бот: ✅ Перевод зафиксирован!
     💰 600 000 ₽ (Наличные)
     📍 Объект: ул. Ленина, 10
     📊 Новый баланс: +45 600 ₽
```

**Acceptance Criteria:**
- Данные записываются на лист «Переводы» в Google Таблицу объекта
- Формат аналогичен существующей таблице (Дата, Сумма, Способ оплаты, Назначение, Остаток, Примечание)
- Колонка «Остаток» содержит формулу для автоматического расчёта
- После записи бот показывает текущий баланс

**Формат записи в Google Sheets (лист «Переводы»):**

| Колонка | Название | Тип | Пример |
|---------|----------|-----|--------|
| A | Дата | ДД.ММ.ГГГГ | 15.09.2025 |
| B | Сумма перевода | Число | 600000 |
| C | Способ оплаты | Текст | Наличные / Перевод СБП / Карта |
| D | Назначение | Текст | Аванс / Материалы / Работа |
| E | Остаток у прораба | Формула | =SUM($B$2:B[N])-SUMPRODUCT(...) |
| F | Примечание | Текст | Первый платёж |

### 3.5 Просмотр баланса

**Команда:** `/balance` или кнопка «Баланс»

**Acceptance Criteria:**
- Показывает сводку по активному объекту: всего переведено, всего потрачено, остаток
- Разбивка расходов по категориям
- Данные берутся из листа «Сводка» Google Таблицы

### 3.6 Управление помощниками

**Команда:** `/helpers`

**Сценарий добавления:**
```
Прораб: /helpers
Бот: Ваши помощники:
     (пока нет помощников)
     [Добавить помощника]
Прораб: [Добавить помощника]
Бот: Введите Telegram username или ID помощника:
Прораб: @ivan_helper
Бот: ✅ Помощник @ivan_helper добавлен.
     Он получит доступ ко всем вашим объектам.
```

**Acceptance Criteria:**
- Прораб добавляет помощника по Telegram username или user ID
- Помощник автоматически получает доступ ко ВСЕМ объектам прораба (текущим и будущим)
- Помощник имеет те же возможности по внесению расходов и переводов
- Помощник НЕ может: создавать/удалять объекты, управлять другими помощниками, архивировать объекты
- В колонке «Кто внёс» записывается имя помощника
- Прораб может удалить помощника (soft delete через `revoked_at`)
- Повторное добавление ранее удалённого помощника — reactivation (обнуление `revoked_at`)
- Помощнику не нужно быть в `FOREMAN_TELEGRAM_IDS` — запись в `helpers` достаточна для доступа

**Данные помощников в PostgreSQL:**

| Поле | Тип | Описание |
|------|-----|----------|
| id | UUID | PK |
| telegram_id | BIGINT | Telegram ID помощника |
| username | TEXT, nullable | @username помощника |
| display_name | TEXT | Отображаемое имя (из Telegram) |
| created_at | TIMESTAMPTZ | Дата добавления |
| revoked_at | TIMESTAMPTZ, nullable | Дата отзыва (soft delete) |

**UNIQUE constraint:** (telegram_id)

---

## 4. Рекомендации по техническому стеку

### 4.1 Основной стек

| Компонент | Технология | Обоснование |
|-----------|------------|-------------|
| Язык | Python 3.11+ | Выбор пользователя, богатая экосистема для ML/AI |
| Telegram-бот | aiogram 3.x | Асинхронный, FSM из коробки, активное сообщество |
| DI-фреймворк | **dishka** | Async-native DI с иерархическими скоупами (APP/REQUEST), auto-wiring, интеграция с aiogram |
| База данных | PostgreSQL 18 | Надёжность, JSON-поддержка, полнотекстовый поиск |
| ORM | SQLAlchemy 2.0 + alembic | Async-поддержка, миграции |
| Google Sheets + Drive | **aiogoogle** + Google OAuth2 (отдельный аккаунт) | Единый async-клиент для Sheets API v4 и Drive API v3. Нативный asyncio, не блокирует event loop aiogram. Отдельный Google-аккаунт через OAuth2 (refresh_token) |
| LLM (все задачи) | **pydantic-ai** — единый фреймворк | См. раздел 4.4 — model-agnostic, типобезопасный, structured output из коробки |
| Хостинг | VPS (Ubuntu 22.04+) | Полный контроль, предсказуемые затраты |
| Развёртывание | Coolify + GitHub | Автоматический деплой при push в main |
| Контейнеризация | Docker + docker-compose | Coolify управляет контейнерами |

### 4.2 Архитектура

```
┌─────────────────┐     ┌──────────────────────┐     ┌─────────────────┐
│   Telegram API   │────▶│   aiogram Bot App     │────▶│   PostgreSQL    │
│   (пользователь) │◀────│                      │     │   (метаданные)  │
└─────────────────┘     │  ┌──────────────────┐ │     └─────────────────┘
                        │  │   FSM State       │ │
                        │  └──────────────────┘ │     ┌─────────────────┐
                        │  ┌──────────────────┐ │────▶│  Google Sheets   │
                        │  │ pydantic-ai      │ │     │  (финансы)      │
                        │  │ Agents           │ │     └─────────────────┘
                        │  │ (model-agnostic) │ │
                        │  └──────────────────┘ │     ┌─────────────────┐
                        └──────────────────────┘     │  Google Drive    │
                               │                     │  (фото чеков)   │
                        ┌──────┴──────┐               └─────────────────┘
                        │ LLM API     │
                        │ (один из):  │
                        │ • Claude    │
                        │ • GPT-4o   │
                        │ • Gemini   │
                        └─────────────┘
```

### 4.3 Структура проекта

```
foreman-bot/
├── pyproject.toml              # Зависимости, ruff, mypy, pytest конфиг
├── uv.lock                     # Lockfile (генерируется uv)
├── docker-compose.yml          # Для локальной разработки
├── Dockerfile
├── coolify.json                # Конфигурация для Coolify
├── .env.example
├── alembic/                    # Миграции БД
│   ├── alembic.ini
│   └── versions/
├── src/
│   ├── bot/
│   │   ├── __init__.py
│   │   ├── main.py             # Точка входа, настройка aiogram
│   │   ├── handlers/
│   │   │   ├── start.py        # /start, онбординг
│   │   │   ├── projects.py     # CRUD объектов
│   │   │   ├── expenses.py     # Фиксация расходов (текст, фото, PDF)
│   │   │   ├── transfers.py    # Фиксация переводов
│   │   │   ├── balance.py      # Просмотр баланса
│   │   │   └── helpers.py      # Управление помощниками
│   │   ├── keyboards/
│   │   │   ├── main_menu.py
│   │   │   └── inline.py
│   │   ├── states/
│   │   │   ├── project.py      # FSM-состояния для создания объекта
│   │   │   ├── expense.py      # FSM для ввода расхода
│   │   │   └── transfer.py     # FSM для перевода
│   │   └── middlewares/
│   │       └── auth.py         # Проверка прав доступа
│   ├── services/
│   │   ├── google_client.py        # Инициализация aiogoogle + OAuth2 (UserCreds + ClientCreds)
│   │   ├── llm/
│   │   │   ├── agents.py           # Pydantic-ai агенты (receipt_agent, text_expense_agent)
│   │   │   ├── schemas.py          # Pydantic-модели для output (ReceiptResult, TextExpenseResult)
│   │   │   └── prompts.py          # Инструкции для агентов
│   │   ├── sheets/
│   │   │   ├── client.py           # Обёртка над aiogoogle (Sheets API v4)
│   │   │   ├── templates.py        # Шаблоны таблиц (формулы, заголовки)
│   │   │   └── operations.py       # CRUD для расходов/переводов
│   │   └── storage/
│   │       └── drive.py            # Загрузка чеков в Google Drive (aiogoogle Drive API v3)
│   ├── models/
│   │   ├── project.py
│   │   └── helper.py
│   └── config.py               # Настройки через pydantic-settings
└── tests/
    ├── conftest.py
    ├── test_handlers/
    ├── test_services/
    └── test_models/
```

### 4.4 LLM через pydantic-ai

Вместо самописной абстракции с отдельными SDK для каждого провайдера (anthropic, openai, google-generativeai) используется **pydantic-ai** — model-agnostic фреймворк от команды Pydantic. Он предоставляет единый интерфейс для всех провайдеров, типобезопасный structured output через Pydantic-модели и встроенную валидацию с автоматическими retry.

**Конфигурация через `.env`:**

```env
# Модель для vision-задач (распознавание чеков, фото, PDF)
LLM_VISION_MODEL=openai/gpt-4.1-mini

# Модель для текстовых задач (парсинг текстовых расходов)
LLM_TEXT_MODEL=openai/gpt-4.1-nano

# Custom base_url для OpenAI-compatible прокси (vsellm.ru)
# Если задан — модель создаётся как OpenAIChatModel через OpenAIProvider
LLM_VISION_BASE_URL=https://api.vsellm.ru/v1
LLM_VISION_API_KEY=sk-...
LLM_TEXT_BASE_URL=https://api.vsellm.ru/v1
LLM_TEXT_API_KEY=sk-...

# Прораб + отладочные пользователи (полный доступ)
# Помощники добавляются через /helpers, им не нужно быть в этом списке
FOREMAN_TELEGRAM_IDS=[123456789,987654321]

# ID корневой папки Google Drive (создаётся вручную, доступ прорабу — вручную)
GOOGLE_DRIVE_ROOT_FOLDER_ID=1aBcDeFgHiJkLmNoPqRsTuVwXyZ
```

**Архитектура — определение агентов:**

```python
# src/services/llm/schemas.py — Pydantic-модели для structured output
from pydantic import BaseModel, Field
from typing import Literal

class TextExpenseResult(BaseModel):
    """Результат парсинга текстового расхода."""
    description: str = Field(description="Краткое описание (магазин + товар/услуга)")
    amount: float | None = Field(description="Сумма в рублях, None если не распознана")
    category: Literal["Материалы", "Работа", "Доставка", "Прочее"]
    notes: str = Field(default="", description="Дополнительные детали")

class ReceiptItem(BaseModel):
    name: str
    quantity: float | None = None
    unit_price: float | None = None
    total_price: float | None = None

class ReceiptResult(BaseModel):
    """Результат распознавания чека/PDF."""
    store: str | None = Field(default=None, description="Название магазина/поставщика")
    description: str = Field(description="Краткое описание: магазин + тип товаров/услуг, напр. 'Леруа Мерлен - сантехника'")
    date: str | None = Field(default=None, description="Дата в формате ДД.ММ.ГГГГ")
    total: float = Field(description="Общая сумма")
    category: Literal["Материалы", "Работа", "Доставка", "Прочее"]
    items: list[ReceiptItem] = Field(default_factory=list)
    confidence: int = Field(ge=0, le=100, description="Уверенность в распознавании 0-100")
```

```python
# services/llm/agents.py — определение агентов (без модели — передаётся при вызове)
from pydantic_ai import Agent, ModelSettings
from .schemas import TextExpenseResult, ReceiptResult
from .prompts import TEXT_EXPENSE_INSTRUCTIONS, RECEIPT_INSTRUCTIONS

text_expense_agent = Agent(
    output_type=TextExpenseResult,
    instructions=TEXT_EXPENSE_INSTRUCTIONS,
    retries=2,
    model_settings=ModelSettings(temperature=0.0),
)

receipt_agent = Agent(
    output_type=ReceiptResult,
    instructions=RECEIPT_INSTRUCTIONS,
    retries=2,
    model_settings=ModelSettings(temperature=0.0),
)

# services/llm/model_factory.py — фабрика моделей
# Если base_url задан → OpenAIChatModel(model, provider=OpenAIProvider(base_url, api_key))
# Иначе → строка "провайдер:модель" для pydantic-ai
# LLMModels dataclass предоставляется через DI (scope=APP)

# Вызов: agent.run(user_message, model=llm_models.text)
```

```python
# Использование в хендлерах — парсинг текстового расхода
result = await text_expense_agent.run(user_message)
expense = result.output  # TextExpenseResult — уже валидированный Pydantic-объект
if expense.amount is None:
    await message.reply("Не удалось определить сумму. Введите сумму числом:")
    return

# Использование в хендлерах — распознавание фото чека
from pydantic_ai import BinaryContent

result = await receipt_agent.run([
    "Распознай этот чек.",
    BinaryContent(data=image_bytes, media_type="image/jpeg"),
])
receipt = result.output  # ReceiptResult — уже валидированный Pydantic-объект
if receipt.confidence < 80:
    await message.reply("Распознавание неуверенное, проверьте данные...")

# Использование в хендлерах — распознавание PDF
result = await receipt_agent.run([
    "Распознай этот документ.",
    BinaryContent(data=pdf_bytes, media_type="application/pdf"),
])
receipt = result.output  # Тот же ReceiptResult
```

**Acceptance Criteria:**
- Смена LLM-провайдера = изменение переменных в `.env` (модель + опционально base_url/api_key)
- Поддержка OpenAI-compatible прокси (vsellm.ru) через custom base_url — обязательная функциональность
- Оба агента используют типизированный output (Pydantic-модели), валидация автоматическая
- Агенты создаются без модели — модель передаётся при вызове `agent.run(model=...)` через DI (`LLMModels`)
- Инструкции (промпты) общие для всех провайдеров (хранятся в `prompts.py`)
- Рекомендуемый стек: **GPT-4.1 nano** (текст) + **GPT-4.1 mini** (vision/чеки/PDF) через vsellm.ru — ~$0.25/мес
- При невалидном ответе от LLM pydantic-ai автоматически делает retry с описанием ошибки валидации

### 4.5 Google APIs через aiogoogle (OAuth2)

Вместо синхронных библиотек `gspread` и `google-api-python-client` используется **[aiogoogle](https://github.com/omarryhan/aiogoogle)** — полностью асинхронный клиент для Google APIs, работающий через Discovery Service. Это позволяет не блокировать event loop aiogram при работе с Google Sheets и Drive.

**Почему OAuth2, а не Service Account:**
- Service Account создаёт таблицы на своём внутреннем Drive — прораб их не видит без шаринга
- Service Account не может полноценно создавать Google Spreadsheets (ограничения API)
- OAuth2 с отдельным Google-аккаунтом решает обе проблемы: таблицы принадлежат аккаунту, шаринг работает штатно

**Схема авторизации:**
- Создаётся отдельный Google-аккаунт (не личный прораба), который выступает как «псевдо-сервисный»
- В Google Cloud Console создаётся OAuth2 Desktop App → `client_id` + `client_secret`
- Одноразовый CLI-скрипт `scripts/google_oauth.py` выполняет OAuth2 flow → получает `refresh_token`
- Бот использует `refresh_token` для автоматического обновления `access_token` при каждом запуске
- Таблицы создаются от имени этого аккаунта, затем шарятся прорабу (edit) и заказчику (view)

**Обоснование выбора aiogoogle:**
- Нативный asyncio — не блокирует event loop (в отличие от gspread, который синхронный)
- Единая библиотека для Sheets API v4 и Drive API v3 (вместо двух отдельных: gspread + google-api-python-client)
- Поддержка OAuth2 (UserCreds) и Service Account из коробки
- Работа с любым Google API через единый Discovery-based интерфейс
- Поддержка загрузки файлов через `upload_file` параметр
- Лёгкая библиотека без тяжёлых зависимостей

**Переменные окружения:**

```env
GOOGLE_CLIENT_ID=...              # OAuth2 Desktop app client ID
GOOGLE_CLIENT_SECRET=...          # OAuth2 client secret
GOOGLE_REFRESH_TOKEN=...          # Получается однократно через scripts/google_oauth.py
```

**Инициализация клиента (OAuth2):**

```python
# foreman_expense_bot/services/google_client.py
from aiogoogle.auth.creds import UserCreds, ClientCreds

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

def create_user_creds(settings: Settings) -> UserCreds:
    """Создаёт UserCreds из refresh_token в конфиге."""
    return UserCreds(
        access_token=None,  # будет получен автоматически при первом запросе
        refresh_token=settings.google_refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        scopes=SCOPES,
    )

def create_client_creds(settings: Settings) -> ClientCreds:
    """Создаёт ClientCreds из client_id/client_secret в конфиге."""
    return ClientCreds(
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
        scopes=SCOPES,
    )
```

**DI-провайдер (dishka):**

```python
# foreman_expense_bot/di/providers.py
class GoogleProvider(Provider):
    @provide(scope=Scope.APP)
    def get_user_creds(self, settings: Settings) -> UserCreds:
        return create_user_creds(settings)

    @provide(scope=Scope.APP)
    def get_client_creds(self, settings: Settings) -> ClientCreds:
        return create_client_creds(settings)

    @provide(scope=Scope.REQUEST)
    async def get_aiogoogle(
        self, user_creds: UserCreds, client_creds: ClientCreds,
    ) -> AsyncIterator[Aiogoogle]:
        async with Aiogoogle(user_creds=user_creds, client_creds=client_creds) as aiogoogle:
            yield aiogoogle
```

**Работа с Google Sheets API v4 (примеры):**

```python
# foreman_expense_bot/services/sheets/client.py

async def create_spreadsheet(aiogoogle: Aiogoogle, title: str) -> dict:
    """Создаёт новую Google Таблицу."""
    sheets_v4 = await aiogoogle.discover("sheets", "v4")
    return await aiogoogle.as_user(
        sheets_v4.spreadsheets.create(
            json={
                "properties": {"title": title},
                "sheets": [
                    {"properties": {"title": "Расходы"}},
                    {"properties": {"title": "Переводы"}},
                    {"properties": {"title": "Сводка"}},
                ],
            }
        )
    )

async def append_row(aiogoogle: Aiogoogle, spreadsheet_id: str, sheet_name: str, values: list) -> None:
    """Добавляет строку в конец листа."""
    sheets_v4 = await aiogoogle.discover("sheets", "v4")
    await aiogoogle.as_user(
        sheets_v4.spreadsheets.values.append(
            spreadsheetId=spreadsheet_id,
            range=f"{sheet_name}!A:G",
            valueInputOption="USER_ENTERED",
            json={"values": [values]},
        )
    )

async def get_values(aiogoogle: Aiogoogle, spreadsheet_id: str, range_name: str) -> list:
    """Читает значения из диапазона."""
    sheets_v4 = await aiogoogle.discover("sheets", "v4")
    result = await aiogoogle.as_user(
        sheets_v4.spreadsheets.values.get(
            spreadsheetId=spreadsheet_id,
            range=range_name,
        )
    )
    return result.get("values", [])

async def batch_update(aiogoogle: Aiogoogle, spreadsheet_id: str, requests: list) -> None:
    """Выполняет пакетное обновление (формулы, форматирование)."""
    sheets_v4 = await aiogoogle.discover("sheets", "v4")
    await aiogoogle.as_user(
        sheets_v4.spreadsheets.batchUpdate(
            spreadsheetId=spreadsheet_id,
            json={"requests": requests},
        )
    )
```

**Работа с Google Drive API v3 (примеры):**

```python
# foreman_expense_bot/services/storage/drive.py
import tempfile

async def create_folder(aiogoogle: Aiogoogle, name: str, parent_id: str | None = None) -> str:
    """Создаёт папку в Google Drive, возвращает folder ID."""
    drive_v3 = await aiogoogle.discover("drive", "v3")
    metadata = {
        "name": name,
        "mimeType": "application/vnd.google-apps.folder",
    }
    if parent_id:
        metadata["parents"] = [parent_id]
    folder = await aiogoogle.as_user(
        drive_v3.files.create(json=metadata, fields="id")
    )
    return folder["id"]

async def upload_file(
    aiogoogle: Aiogoogle,
    file_bytes: bytes,
    filename: str,
    mime_type: str,
    folder_id: str,
) -> dict:
    """Загружает файл в Google Drive, возвращает {id, webViewLink}."""
    with tempfile.NamedTemporaryFile(delete=False, suffix=filename) as tmp:
        tmp.write(file_bytes)
        tmp_path = tmp.name

    drive_v3 = await aiogoogle.discover("drive", "v3")
    return await aiogoogle.as_user(
        drive_v3.files.create(
            upload_file=tmp_path,
            fields="id,webViewLink",
            json={
                "name": filename,
                "parents": [folder_id],
            },
        )
    )

async def share_file(aiogoogle: Aiogoogle, file_id: str, email: str, role: str = "reader") -> None:
    """Расшаривает файл/папку пользователю по email."""
    drive_v3 = await aiogoogle.discover("drive", "v3")
    await aiogoogle.as_user(
        drive_v3.permissions.create(
            fileId=file_id,
            json={
                "type": "user",
                "role": role,
                "emailAddress": email,
            },
            sendNotificationEmail=False,
        )
    )
```

**Одноразовый OAuth2 setup (scripts/google_oauth.py):**

```python
# Запуск: uv run python scripts/google_oauth.py
# 1. Открывает браузер → авторизация Google-аккаунта
# 2. Получает authorization code
# 3. Обменивает на refresh_token
# 4. Выводит GOOGLE_REFRESH_TOKEN=... для вставки в .env
```

**Technical Considerations:**
- `aiogoogle.discover()` загружает discovery document один раз; для оптимизации можно кешировать объект API в памяти
- `upload_file` в aiogoogle принимает путь к файлу на диске (не bytes напрямую), поэтому используется tempfile
- Для потоковой загрузки доступен параметр `pipe_from` (async iterable), что полезно для больших файлов
- `as_user()` автоматически обновляет `access_token` через `refresh_token` + `client_creds` при истечении срока
- `refresh_token` не меняется (Google OAuth2 для Desktop apps) — достаточно получить один раз
- Все вызовы полностью асинхронные — не нужен `run_in_executor` как для gspread
- `Aiogoogle` принимает `user_creds` и `client_creds` через конструктор, DI-провайдер инжектит через dishka

### 4.6 Хранение чеков в Google Drive

Фото чеков и PDF-документы сохраняются в Google Drive через aiogoogle (Drive API v3), а ссылка записывается в Google Таблицу.

**Алгоритм:**
1. Прораб отправляет фото/PDF → бот скачивает файл
2. Бот загружает файл в Google Drive (папка объекта) через `drive_v3.files.create(upload_file=...)`
3. Бот получает `webViewLink` из ответа Drive API
4. Ссылка записывается в колонку «Чек» таблицы через `sheets_v4.spreadsheets.values.append()`
5. Файл доступен по ссылке всем, у кого есть доступ к папке

**Структура папок в Google Drive:**
```
Учёт расходов/                                    ← корневая папка (GOOGLE_DRIVE_ROOT_FOLDER_ID в .env, создаётся вручную)
├── ул. Ленина, 10/                    ← папка проекта (drive_folder_id)
│   ├── Расходы - ул. Ленина, 10.gsheet  ← таблица проекта
│   └── Чеки/                                     ← папка для чеков (receipts_folder_id)
│       ├── 2025-10-16_Лемана_ПРО_85000.jpg
│       ├── 2025-10-17_Демонтаж_45000.pdf
│       └── ...
├── Ленина 15, офис 3/
│   ├── Расходы - Ленина 15, офис 3.gsheet
│   └── Чеки/
│       └── ...
```

**Доступ к Google Drive:**
- Корневая папка — доступ прорабу выдаётся вручную
- Папка проекта — read-only заказчику (без уведомления), если указан email
- Таблица проекта — read-only заказчику (с уведомлением), если указан email

**Формат имени файла:** `ГГГГ-ММ-ДД_Описание_Сумма.расширение`

**Данные в Google Sheets (обновлённая колонка «Чек»):**
- Вместо текста «Фото от ДД.ММ» записывается гиперссылка: `=HYPERLINK("https://drive.google.com/file/d/...", "Фото от 16.10")`
- Заказчик может кликнуть и увидеть оригинал чека

**Данные в PostgreSQL (дополнительные поля в таблице расходов, опционально):**

| Поле | Тип | Описание |
|------|-----|----------|
| drive_file_id | TEXT, nullable | Google Drive file ID чека |
| drive_file_url | TEXT, nullable | Прямая ссылка на файл |

### 4.7 Развёртывание через Coolify

**Coolify** — self-hosted PaaS (альтернатива Heroku/Vercel), устанавливается на VPS.

**Процесс деплоя:**
1. Код пушится в GitHub-репозиторий
2. Coolify отслеживает push в ветку `main`
3. Coolify автоматически собирает Docker-образ и разворачивает новую версию
4. Zero-downtime деплой через health checks

**Конфигурация в Coolify:**
- Подключить GitHub-репозиторий
- Указать `Dockerfile` как build-метод
- Настроить переменные окружения (все из `.env`)
- PostgreSQL развёрнуть как отдельный сервис в Coolify
- Настроить автоматический деплой при push в `main`

**docker-compose.yml (для локальной разработки):**
```yaml
services:
  bot:
    build: .
    env_file: .env
    depends_on:
      - db
    restart: unless-stopped

  db:
    image: postgres:18-alpine
    environment:
      POSTGRES_DB: foreman_bot
      POSTGRES_USER: bot
      POSTGRES_PASSWORD: ${DB_PASSWORD}
    volumes:
      - pgdata:/var/lib/postgresql/data
    restart: unless-stopped

volumes:
  pgdata:
```

**Dockerfile (с uv):**
```dockerfile
FROM python:3.11-slim

# Установить uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

# Копировать файлы зависимостей
COPY pyproject.toml uv.lock ./

# Установить зависимости (без dev)
RUN uv sync --frozen --no-dev

# Копировать исходный код
COPY src/ src/
COPY alembic/ alembic/
COPY alembic.ini .

CMD ["uv", "run", "python", "-m", "src.bot.main"]
```

### 4.8 Dependency Injection: dishka

Для управления зависимостями используется **dishka** — async-native DI-фреймворк с иерархическими скоупами, auto-wiring и нативной интеграцией с aiogram.

**Обоснование:**
- Устраняет module-level singletons (engine, session_factory) — всё управляется контейнером
- Гарантированный cleanup ресурсов (engine.dispose(), session.close()) через generator-финализацию
- Нативная интеграция с aiogram: `setup_dishka(container, dp, auto_inject=True)` → `FromDishka[T]` в хендлерах
- Тестируемость: в тестах собирается отдельный контейнер с тестовыми провайдерами
- Единая точка конфигурации зависимостей — провайдеры по доменам

**Скоупы:**
- **APP**: `Settings`, `AsyncEngine`, `async_sessionmaker`, Redis-клиент, Google-клиент (живут всё время работы бота)
- **REQUEST**: `AsyncSession`, репозитории, сервисы (создаются на каждый Telegram Update, cleanup автоматический)

**Структура провайдеров:**

```python
# foreman_expense_bot/di/providers.py
from dishka import Provider, Scope, provide, from_context

class ConfigProvider(Provider):
    settings = from_context(provides=Settings, scope=Scope.APP)

class DatabaseProvider(Provider):
    # APP: engine (yield → dispose), sessionmaker
    # REQUEST: session (yield → close)

class RepositoryProvider(Provider):
    scope = Scope.REQUEST
    project_repo = provide(ProjectRepo)
    helper_repo = provide(HelperRepo)

class ServiceProvider(Provider):
    scope = Scope.REQUEST
    # project_service, expense_service, transfer_service...
```

**Интеграция с aiogram:**

```python
container = make_async_container(
    ConfigProvider(), DatabaseProvider(),
    RepositoryProvider(), ServiceProvider(),
    AiogramProvider(),
    context={Settings: settings},
)
setup_dishka(container=container, router=dp, auto_inject=True)
```

**Хендлеры:**

```python
@router.message(CommandStart())
async def cmd_start(message: Message, service: FromDishka[ProjectService]) -> None:
    ...
```

**Middleware (AuthMiddleware):** Dishka `@inject` не работает в aiogram middleware — зависимости достаются напрямую через `data["dishka_container"]`.

**Тесты:** Собирается отдельный контейнер с тестовыми провайдерами (реальный PostgreSQL, моки Google API/LLM).

---

## 5. Концептуальная модель данных

### 5.1 PostgreSQL (метаданные бота)

#### Таблица: foremen (прорабы)

| Поле | Тип | Ограничения | Описание |
|------|-----|-------------|----------|
| telegram_id | BIGINT | PK | Telegram user ID |
| first_name | VARCHAR(255) | NOT NULL | Имя из Telegram |
| username | VARCHAR(255) | nullable | @username |
| active_project_id | UUID | FK → projects.id, nullable | Текущий активный объект |
| created_at | TIMESTAMPTZ | DEFAULT NOW() | |
| updated_at | TIMESTAMPTZ | DEFAULT NOW() | |

#### Таблица: projects (объекты)

| Поле | Тип | Ограничения | Описание |
|------|-----|-------------|----------|
| id | UUID | PK, DEFAULT gen_random_uuid() | |
| foreman_id | BIGINT | FK → foremen.telegram_id, NOT NULL | Владелец |
| address | TEXT | NOT NULL | Адрес объекта |
| client_name | VARCHAR(255) | nullable | Имя заказчика |
| client_email | VARCHAR(255) | nullable | Email заказчика |
| spreadsheet_id | VARCHAR(255) | NOT NULL, UNIQUE | ID Google Таблицы |
| spreadsheet_url | TEXT | NOT NULL | Полная ссылка |
| drive_folder_id | VARCHAR(255) | NOT NULL | ID папки проекта в Google Drive |
| receipts_folder_id | VARCHAR(255) | NOT NULL | ID папки «Чеки» внутри папки проекта |
| status | VARCHAR(20) | DEFAULT 'active' | active / archived |
| created_at | TIMESTAMPTZ | DEFAULT NOW() | |

#### Таблица: helpers (помощники)

| Поле | Тип | Ограничения | Описание |
|------|-----|-------------|----------|
| id | UUID | PK | |
| foreman_id | BIGINT | FK → foremen.telegram_id, NOT NULL | Прораб-владелец |
| telegram_id | BIGINT | NOT NULL | Telegram ID помощника |
| username | VARCHAR(255) | nullable | @username |
| display_name | VARCHAR(255) | NOT NULL | Имя для записей в таблице |
| created_at | TIMESTAMPTZ | DEFAULT NOW() | |

**UNIQUE constraint:** (foreman_id, telegram_id) — один помощник не дублируется у одного прораба.

> **Примечание:** В v1 помощники имеют доступ ко всем объектам прораба. Таблица `helper_projects` для ограничения по объектам — кандидат для v2.

### 5.2 Google Sheets (финансовые данные по объекту)

При создании объекта бот создаёт таблицу с тремя листами:

#### Лист «Расходы»

| Колонка | Заголовок | Тип данных | Примечание |
|---------|-----------|------------|------------|
| A | Дата | Дата (формат ДД.ММ.ГГГГ) | Дата покупки. **Важно:** ячейки форматируются как Date |
| B | Категория | Текст | Материалы / Работа / Доставка / Прочее |
| C | Поставщик/Описание | Текст | Магазин или описание работы |
| D | Сумма | Число | Без символа валюты, без пробелов |
| E | Чек | Текст/Гиперссылка | Ссылка на Google Drive или «—» |
| F | Кто внёс | Текст | Имя пользователя из Telegram |
| G | Примечание | Текст | Детализация позиций из чека |

**Technical Considerations по формату дат:**
- Бот записывает даты через Google Sheets API как **реальные Date-значения** (не текст)
- Для этого используется `valueInputOption="USER_ENTERED"` в aiogoogle (`sheets_v4.spreadsheets.values.append()`), а дата передаётся в формате `ДД.ММ.ГГГГ` (Google Sheets автоматически конвертирует в Date)
- Ячейки колонки A форматируются через API: `numberFormat: { type: "DATE", pattern: "dd.mm.yyyy" }`
- Это решает проблему ломающихся формул, которые пытались парсить текстовые даты строковыми функциями

#### Лист «Переводы»

| Колонка | Заголовок | Тип данных | Примечание |
|---------|-----------|------------|------------|
| A | Дата | Дата (формат ДД.ММ.ГГГГ) | Дата перевода. Реальный Date, не текст |
| B | Сумма перевода | Число | Без символа валюты |
| C | Способ оплаты | Текст | Перевод СБП / Наличные / Карта |
| D | Назначение | Текст | Аванс / Материалы / Работа |
| E | Остаток у прораба | Формула | См. ниже — упрощённая формула |
| F | Примечание | Текст | |

**Формула для колонки E «Остаток» (строка N):**

```
=SUM($B$2:B[N]) - SUMIFS('Расходы'!D:D, 'Расходы'!A:A, "<="&A[N])
```

Пример для строки 2:
```
=SUM($B$2:B2) - SUMIFS('Расходы'!D:D, 'Расходы'!A:A, "<="&A2)
```

Формула использует весь диапазон колонки (`D:D`, `A:A`) — не ломается при любом количестве строк. `SUMIFS` нативно сравнивает даты, если ячейки содержат реальные Date-значения (а не текст). **Важно:** работает корректно ТОЛЬКО если даты в обоих листах — реальные Date-значения, а не текст. Поэтому бот должен записывать даты через `value_input_option="USER_ENTERED"`.

#### Лист «Сводка»

Содержит формулы для автоматического расчёта:

| Ячейка | Содержание | Формула |
|--------|------------|---------|
| B3 | Всего переведено | `=SUM('Переводы'!B:B)` |
| B4 | Всего потрачено | `=SUM('Расходы'!D:D)` |
| B5 | Остаток | `=B3-B4` |
| B10 | Материалы | `=SUMIF('Расходы'!B:B,"Материалы",'Расходы'!D:D)` |
| C10 | % Материалы | `=IF(B4=0,0,B10/B4*100)` |
| B11 | Работа | `=SUMIF('Расходы'!B:B,"Работа",'Расходы'!D:D)` |
| C11 | % Работа | `=IF(B4=0,0,B11/B4*100)` |
| B12 | Доставка | `=SUMIF('Расходы'!B:B,"Доставка",'Расходы'!D:D)` |
| C12 | % Доставка | `=IF(B4=0,0,B12/B4*100)` |
| B13 | Прочее | `=SUMIF('Расходы'!B:B,"Прочее",'Расходы'!D:D)` |
| C13 | % Прочее | `=IF(B4=0,0,B13/B4*100)` |

Формулы на листе «Сводка» остаются прежними — они уже используют полные диапазоны колонок (`B:B`, `D:D`) и не зависят от формата дат.

---

## 6. Принципы UI-дизайна (Telegram Bot UX)

### 6.1 Навигация

**Главное меню (ReplyKeyboard, persistent):**
```
┌─────────────────────────────────────┐
│  📍 [Активный объект: ул. Ленина, 10]  │
├──────────────┬──────────────────────┤
│  📝 Расход   │  💰 Перевод          │
├──────────────┼──────────────────────┤
│  📊 Баланс   │  🏗 Объекты          │
└──────────────┴──────────────────────┘
```

### 6.2 Принципы взаимодействия

- **Быстрый ввод расхода:** Прораб может просто отправить текст «ламинат 85000» или фото чека БЕЗ команды — бот автоматически распознаёт это как расход и записывает в активный объект
- **Inline-кнопки** для выбора из списка (объекты, категории, способы оплаты)
- **Reply-кнопки** для основного меню (всегда видны)
- **Подтверждение** — каждое действие сопровождается кратким сообщением с результатом
- **Минимум шагов** — создание расхода текстом = 1 сообщение, создание расхода фото = 1 фото
- **Контекст** — бот всегда показывает активный объект, чтобы прораб не записал расход не туда

### 6.3 Обработка ошибок

- Если нет активного объекта — предложить выбрать или создать
- Если сумма не распознана — переспросить: «Не удалось определить сумму. Введите сумму числом:»
- Если чек нечитаемый — предложить отправить заново или ввести вручную
- Ошибки Google Sheets API — повторить 3 раза с задержкой, при неудаче сохранить в очередь

---

## 7. Соображения по безопасности

### 7.1 Аутентификация и авторизация

- **Аутентификация** через Telegram user ID (встроена в протокол Telegram Bot API)
- **Авторизация** на уровне middleware aiogram: каждый запрос проверяет, является ли пользователь прорабом или помощником с доступом к данному объекту
- **Нет публичного доступа** — бот отвечает только зарегистрированным пользователям (прорабам и их помощникам)

### 7.2 Защита данных

- Google Service Account credentials хранятся в `.env` файле, НЕ в коде
- Telegram Bot Token — аналогично
- API Keys для LLM-провайдеров — аналогично
- PostgreSQL пароль — аналогично
- Все секреты передаются через переменные окружения

### 7.3 Разграничение доступа к Google Sheets

- Сервисный аккаунт Google — владелец таблиц
- Прораб получает права editor
- Заказчик получает права viewer
- Помощники не получают прямого доступа к таблицам (только через бота)

---

## 8. Этапы разработки / Milestones

### Этап 1: MVP — Базовый бот (2–3 недели)

**Цель:** Бот умеет создавать объекты, принимать расходы текстом и показывать баланс.

| Задача | Приоритет | Оценка |
|--------|-----------|--------|
| Инициализация проекта из cookiecutter-шаблона (uv, ruff, mypy, pytest) | P0 | 0.5 дня |
| Настройка Docker, PostgreSQL, aiogram, Coolify | P0 | 2 дня |
| Модели БД + миграции (foremen, projects) | P0 | 1 день |
| /start + онбординг | P0 | 1 день |
| Создание объекта + автоматическая Google Таблица | P0 | 3 дня |
| Выбор активного объекта | P0 | 1 день |
| Настройка pydantic-ai агентов (schemas + agents + prompts) | P0 | 0.5 дня |
| Фиксация расхода текстом (pydantic-ai text_expense_agent) | P0 | 2 дня |
| Просмотр баланса | P0 | 1 день |
| Основное меню (ReplyKeyboard) | P0 | 1 день |

**Acceptance Criteria этапа:**
- Прораб может создать объект, записать расход текстом, увидеть баланс
- Google Таблица создаётся автоматически с правильной структурой

### Этап 2: Распознавание чеков (1–2 недели)

**Цель:** Бот умеет распознавать чеки с фото и PDF.

| Задача | Приоритет | Оценка |
|--------|-----------|--------|
| Распознавание фото чека через pydantic-ai receipt_agent (BinaryContent + vision-модель) | P0 | 2 дня |
| Распознавание PDF через тот же receipt_agent (BinaryContent с media_type PDF) | P0 | 1 день |
| Обработка edge-cases (нечитаемые чеки, нестандартные форматы, low confidence) | P1 | 2 дня |

**Acceptance Criteria этапа:**
- Фото чека → распознанный расход в таблице с детализацией позиций
- PDF счёт → распознанный расход в таблице

### Этап 3: Переводы и помощники (1–2 недели)

**Цель:** Полная функциональность по переводам и управлению помощниками.

| Задача | Приоритет | Оценка |
|--------|-----------|--------|
| Фиксация переводов (/transfer) | P0 | 2 дня |
| Формулы остатков в Google Sheets | P0 | 1 день |
| Модель помощников + миграции | P0 | 1 день |
| Добавление/удаление помощников | P0 | 2 дня |
| Middleware авторизации для помощников | P0 | 1 день |
| Шаринг таблицы заказчику | P1 | 1 день |

**Acceptance Criteria этапа:**
- Прораб может зафиксировать перевод от заказчика
- Помощник может вносить расходы через того же бота
- Заказчик получает view-доступ к таблице

### Этап 4: Полировка и стабильность (1 неделя)

| Задача | Приоритет | Оценка |
|--------|-----------|--------|
| Архивация объектов | P1 | 1 день |
| Обработка ошибок и retry-логика для Google Sheets | P1 | 1 день |
| Логирование и мониторинг | P1 | 1 день |
| Автоматический ввод расхода без команды (фото/текст → расход) | P1 | 2 дня |

---

## 9. Потенциальные проблемы и способы решения

### 9.1 Rate Limits Google Sheets API

**Проблема:** Google Sheets API имеет лимит в 300 запросов в минуту на проект. При 20 объектах и активной работе это может быть узким местом.

**Решение:**
- Использовать batch-запросы (`sheets_v4.spreadsheets.batchUpdate()` через aiogoogle) где возможно
- Реализовать очередь записей с дебаунсингом (записывать расходы пачками каждые 5–10 секунд, а не по одному)
- Кешировать данные сводки в PostgreSQL, обновлять периодически

### 9.2 Качество распознавания чеков

**Проблема:** Мятые, размытые или частично обрезанные чеки могут плохо распознаваться.

**Решение:**
- Использовать GPT-4.1 mini с vision — хорошее качество для русских чеков, PDF, скриншотов при низкой стоимости
- При низкой уверенности (confidence < 80 в `ReceiptResult`) — помечать запись статусом «Проверить» и просить пользователя подтвердить
- Логировать нераспознанные чеки для анализа и улучшения инструкций агента
- pydantic-ai автоматически retry при невалидном structured output, что повышает надёжность

### 9.3 Конкурентная запись в таблицу

**Проблема:** Прораб и помощник могут одновременно записать расход в один и тот же объект, что приведёт к перезаписи строк.

**Решение:**
- Перед каждой записью определять последнюю занятую строку через API
- Использовать append вместо update для новых строк (`sheets_v4.spreadsheets.values.append()` через aiogoogle)
- Реализовать мьютекс/очередь на уровне приложения для записей в одну таблицу

### 9.4 Недоступность внешних сервисов

**Проблема:** Google Sheets API или LLM API могут быть временно недоступны.

**Решение:**
- Retry с экспоненциальным backoff (3 попытки)
- pydantic-ai имеет встроенный HTTP retry для LLM-запросов
- При недоступности Google Sheets — сохранять расход в PostgreSQL с флагом `pending_sync`, синхронизировать при восстановлении
- Уведомлять пользователя: «Расход сохранён, запись в таблицу будет выполнена чуть позже»

### 9.5 Стоимость LLM API

**Проблема:** При активном использовании стоимость вызовов LLM API может расти.

**Оценка расходов (200 чеков + 150 текстовых сообщений/мес, через vsellm.ru ×1.8):**

| Операция | Модель | Стоимость/вызов | Вызовов/мес | Итого/мес |
|----------|--------|-----------------|-------------|-----------|
| Текстовый расход | GPT-4.1 nano ($0.10/$0.40/M) | ~$0.00007 | 150 | ~$0.02 |
| Фото/PDF чека | GPT-4.1 mini ($0.40/$1.60/M) | ~$0.0012 | 200 | ~$0.43 |
| **Итого (прямой API)** | | | | **~$0.25/мес** |
| **Итого (через vsellm.ru)** | | | | **~$0.45/мес** |

**Решение:** GPT-4.1 nano для текста + GPT-4.1 mini для vision через vsellm.ru. Стоимость ничтожна при любом объёме. pydantic-ai позволяет переключать модели через `.env`.

**Дополнительно:** pydantic-ai предоставляет информацию об использовании токенов через `result.usage()`, что позволяет отслеживать затраты программно.

---

## 10. Возможности будущего расширения

### 10.1 Ближайшие (v1.1)

- **Редактирование/удаление расходов** — через бота, с синхронизацией в Google Sheets
- **Поиск по расходам** — «Сколько потрачено в Леруа Мерлен?»
- **Экспорт в PDF** — сводка по объекту для отчётности
- **Уведомления** — напоминание прорабу, если баланс уходит в минус

### 10.2 Среднесрочные (v2.0)

- **Фото как вложения** — сохранение фото чеков в Google Drive с привязкой к записи
- **Мультиязычность** — поддержка узбекского и таджикского для бригад
- **Web-дашборд** — панель для заказчика с графиками расходов (вместо просмотра таблицы)
- **Интеграция с банковскими SMS** — автоматическое создание расходов из SMS о списаниях
- **Observability через Pydantic Logfire** — трассировка LLM-вызовов, мониторинг затрат на токены, дебаг агентов в production

### 10.3 Долгосрочные (v3.0)

- **Мультитенантность** — один бот для нескольких прорабов (SaaS-модель)
- **Сметы и бюджеты** — сравнение план/факт по объекту
- **Аналитика** — средние расходы по категориям, сравнение объектов
- **API для интеграций** — подключение к 1С, CRM и другим системам

---

## 11. Конфигурация и переменные окружения

```env
BOT_TOKEN=                                            # Telegram Bot API token
DATABASE_URL=postgresql+asyncpg://bot:password@localhost:5432/foreman_bot
REDIS_URL=redis://localhost:6379/0                    # FSM storage + active_project_id
GOOGLE_CLIENT_ID=...                                  # OAuth2 Desktop app client ID
GOOGLE_CLIENT_SECRET=...                              # OAuth2 client secret
GOOGLE_REFRESH_TOKEN=...                              # Получается через scripts/google_oauth.py
GOOGLE_DRIVE_ROOT_FOLDER_ID=...                       # ID корневой папки «Учёт расходов» (создаётся вручную)
LLM_VISION_MODEL=openai/gpt-4.1-mini                  # для фото/PDF чеков
LLM_VISION_BASE_URL=https://api.vsellm.ru/v1          # OpenAI-compatible прокси (опционально)
LLM_VISION_API_KEY=sk-...                              # API-ключ прокси (опционально)
LLM_TEXT_MODEL=openai/gpt-4.1-nano                     # для текстовых расходов
LLM_TEXT_BASE_URL=https://api.vsellm.ru/v1             # OpenAI-compatible прокси (опционально)
LLM_TEXT_API_KEY=sk-...                                # API-ключ прокси (опционально)
FOREMAN_TELEGRAM_IDS=[123456789]                      # JSON-массив: прораб + отладка
LOG_LEVEL=INFO                                        # TRACE|DEBUG|INFO|SUCCESS|WARNING|ERROR|CRITICAL
LOG_FORMAT=text                                       # text|json
```

---

## 12. Настройка проекта и зависимости

### 12.1 Инициализация проекта

Проект создаётся из cookiecutter-шаблона [a1d4r/python-project-template](https://github.com/a1d4r/python-project-template), который настраивает современный Python-проект с best practices:

```bash
# Установить uv (если не установлен)
curl -LsSf https://astral.sh/uv/install.sh | sh

# Создать проект из шаблона
uvx cookiecutter gh:a1d4r/python-project-template
```

### 12.2 Управление пакетами: uv

Проект использует **uv** вместо pip/Poetry — быстрый, надёжный менеджер пакетов для Python.

**pyproject.toml (секция dependencies):**
```toml
[project]
name = "foreman-bot"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = [
    "aiogram>=3.4",
    "sqlalchemy[asyncio]>=2.0",
    "asyncpg>=0.29",
    "alembic>=1.13",
    "aiogoogle>=5.0",                    # Async Google API client (Sheets v4 + Drive v3)
    "pydantic-ai[anthropic,openai,google]>=1.0",  # Единый LLM-фреймворк для всех провайдеров
    "Pillow>=10.0",
    "pydantic>=2.0",
    "pydantic-settings>=2.0",           # Настройки из .env через Pydantic
]

[project.optional-dependencies]
dev = [
    "pytest>=8.0",
    "pytest-asyncio>=0.24",
    "pytest-cov>=5.0",
    "mypy>=1.11",
    "ruff>=0.7",
]
```

> **Примечание:** `pydantic-ai[anthropic,openai,google]` устанавливает pydantic-ai с extras для всех трёх провайдеров. Если используется только один провайдер, можно указать конкретный extra, например `pydantic-ai[anthropic]`. Библиотека заменяет три отдельных SDK: `anthropic`, `openai`, `google-generativeai`. Для работы с Google Sheets и Drive используется `aiogoogle` — единый async-клиент, заменяющий `gspread`, `google-auth` и `google-api-python-client`.

**Основные команды:**
```bash
uv sync                    # Установить зависимости
uv sync --group dev        # Установить с dev-зависимостями
uv add <package>           # Добавить зависимость
uv run pytest              # Запустить тесты
uv run mypy src/           # Проверить типы
uv run ruff check src/     # Линтинг
uv run ruff format src/    # Форматирование
```

### 12.3 Линтинг и форматирование: ruff

**ruff** заменяет flake8, isort, black — один инструмент для всего.

```toml
# pyproject.toml
[tool.ruff]
target-version = "py311"
line-length = 120

[tool.ruff.lint]
select = [
    "E",    # pycodestyle errors
    "W",    # pycodestyle warnings
    "F",    # pyflakes
    "I",    # isort
    "UP",   # pyupgrade
    "B",    # flake8-bugbear
    "SIM",  # flake8-simplify
    "ASYNC", # flake8-async
]

[tool.ruff.lint.isort]
known-first-party = ["src"]
```

### 12.4 Типизация: mypy

Строгая типизация помогает отловить ошибки на этапе разработки.

```toml
# pyproject.toml
[tool.mypy]
python_version = "3.11"
strict = true
plugins = ["pydantic.mypy"]

[[tool.mypy.overrides]]
module = ["aiogoogle.*"]
ignore_missing_imports = true
```

### 12.5 Тестирование: pytest

```toml
# pyproject.toml
[tool.pytest.ini_options]
testpaths = ["tests"]
asyncio_mode = "auto"
```

**Структура тестов:**
```
tests/
├── conftest.py              # Фикстуры (mock Telegram, mock Sheets)
├── test_handlers/
│   ├── test_start.py
│   ├── test_expenses.py
│   └── test_transfers.py
├── test_services/
│   ├── test_llm_agents.py   # Тесты агентов через TestModel/FunctionModel
│   └── test_sheets.py       # Тесты записи в Google Sheets (mock aiogoogle)
└── test_models/
    └── test_project.py
```

> **Примечание по тестированию LLM:** pydantic-ai предоставляет `TestModel` и `FunctionModel` для детерминированного тестирования агентов без реальных API-вызовов. Это устраняет необходимость мокать каждый SDK отдельно.

### 12.6 Конфигурация приложения: pydantic-settings

Вместо ручного чтения `.env` через `python-dotenv` используется **pydantic-settings** — валидация, типизация и документирование настроек:

```python
# foreman_expense_bot/config.py
from typing import Literal
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    bot_token: str
    database_url: str
    redis_url: str = "redis://localhost:6379/0"

    # Google OAuth2 (aiogoogle — отдельный Google-аккаунт)
    google_client_id: str
    google_client_secret: str
    google_refresh_token: str

    # LLM — модель + опциональный прокси (base_url + api_key)
    llm_vision_model: str = "openai/gpt-4.1-mini"
    llm_vision_base_url: str | None = None
    llm_vision_api_key: SecretStr | None = None
    llm_text_model: str = "openai/gpt-4.1-nano"
    llm_text_base_url: str | None = None
    llm_text_api_key: SecretStr | None = None

    # Access control — прораб + отладка (полный доступ)
    foreman_telegram_ids: list[int]

    log_level: Literal["TRACE", "DEBUG", "INFO", "SUCCESS", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_format: Literal["text", "json"] = "text"

@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
```

---

## Приложение A: Инструкции для pydantic-ai агентов

### A.1 Инструкции для text_expense_agent (парсинг текстового расхода)

```
Ты — помощник прораба. Извлеки из сообщения пользователя информацию о расходе на стройке/ремонте.

Правила:
- "85т" = 85000, "85 т.р." = 85000
- "85000р" = 85000, "85 000 рублей" = 85000
- Категорию определяй по ключевым словам:
  - Материалы: ламинат, плитка, краска, обои, цемент, гипсокартон, двери, окна; магазины: Лемана, Леруа Мерлен, ОБИ, Касторама, Максидом, СЭМ; слова: купил, закупка, материал
  - Работа: демонтаж, монтаж, штукатурка, стяжка, установка, покраска; бригада, рабочие, мастер; слова: работа, услуги, сделали
  - Доставка: доставка, привезли, транспорт, газель, перевозка
  - Прочее: всё, что не подходит под другие категории
- Если не можешь определить сумму, верни amount = null
```

> **Примечание:** В отличие от предыдущей версии (v1.1), инструкции больше не содержат требования «ответь в формате JSON» — pydantic-ai автоматически генерирует JSON Schema из `output_type=TextExpenseResult` и передаёт её в LLM. Валидация ответа также автоматическая.

### A.2 Инструкции для receipt_agent (распознавание чека / Vision)

```
Ты — помощник прораба. Распознай этот чек/счёт/PDF-документ и извлеки данные.

Правила:
- Если какое-то поле нечитаемо, поставь null
- confidence — твоя уверенность в правильности распознавания (0–100)
- Дату бери из чека; если не видна, поставь null
- Сумма — всегда число без символа валюты
- Категорию определяй по типу магазина/поставщика и позициям чека
```

> **Примечание:** Structured output (поля store, date, total, category, items, confidence) определяется через Pydantic-модель `ReceiptResult` в `schemas.py`, а не через текст промпта. Это гарантирует валидацию типов и автоматический retry при невалидном ответе LLM.

---

## Приложение B: Команды бота

| Команда | Описание | Доступ |
|---------|----------|--------|
| /start | Запуск бота / главное меню | Все |
| /new | Создать новый объект | Прораб |
| /objects | Список объектов | Прораб, Помощник |
| /select | Выбрать активный объект | Прораб, Помощник |
| /info | Информация об активном объекте | Прораб, Помощник |
| /balance | Баланс активного объекта | Прораб, Помощник |
| /transfer | Зафиксировать перевод | Прораб, Помощник |
| /helpers | Управление помощниками | Прораб |
| /archive | Архивировать объект | Прораб |
| /help | Справка по командам | Все |
