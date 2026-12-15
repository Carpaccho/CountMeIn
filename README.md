# CountMeIn

Учебный проект CountMeIn: сервис совместной оплаты по симулированному QR-коду.

## Документы проекта

- [Техническое задание](./TECHNICAL_SPEC.md)
- [Решения, требующие утверждения](./docs/DECISIONS.md)
- [План реализации MVP](./IMPLEMENTATION_PLAN.md)

Архитектурные решения зафиксированы в `docs/DECISIONS.md`. DevOps-часть проекта будет описана отдельным ТЗ после реализации архитектурного MVP.

## Локальный запуск этапа 1

Нужны Python 3.12 и запущенный PostgreSQL. В PowerShell из корня проекта выполните команды ниже. Создание баз выполняется один раз под ролью PostgreSQL с правом CREATEDB. Если базы уже созданы администратором, пропустите обе команды createdb.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
createdb countmein
createdb countmein_test
Copy-Item .env.example .env
```

Для первого запуска укажите в локальном `.env` адреса баз с нужными параметрами доступа. По умолчанию используется текущий пользователь ОС. Формат URL — `postgresql+psycopg://user:password@localhost:5432/countmein`. Для тестов используйте отдельную базу с суффиксом `_test`. Переменные окружения имеют приоритет над файлом.

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m uvicorn app.main:app --no-access-log
```

Откройте [Swagger UI](http://127.0.0.1:8000/docs) или [health](http://127.0.0.1:8000/health). Health проверяет только работу приложения и возвращает `{"status":"ok"}`. Бизнес-маршруты под `/api/v1` появятся со второго этапа. Ошибки имеют вид `{"error":{"code":"http_404","message":"Not Found"}}`. Собственный журнал приложения пишет JSON с методом, шаблоном маршрута и статусом. Флаг `--no-access-log` отключает дублирующий журнал Uvicorn с полным URL.

Миграция 0001 создаёт исходную отметку версии Alembic. Предметные таблицы добавятся в следующих миграциях. Без `TEST_DATABASE_URL` pytest пропускает интеграционный тест. При заданном адресе он применяет миграции к тестовой БД и проверяет фиксацию и откат транзакций на временной таблице.
