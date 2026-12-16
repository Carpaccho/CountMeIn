# Docker Compose, 16 декабря 2026

[PR № 3](https://github.com/Carpaccho/CountMeIn/pull/3) · [первый прогон на Ubuntu 24.04](https://github.com/Carpaccho/CountMeIn/actions/runs/49778858053) · [сценарий проверки](../../tests/compose_smoke.py)

На ревизии c709034 прошли проверка конфигурации и сборка из Dockerfile. Временная копия содержала .env с нерабочим DATABASE_URL и отдельный .env.compose. BuildKit проверил отсутствие обоих файлов в контексте. В /srv контейнера API файлов .env не обнаружено, UID процесса отличается от 0.

В одноразовой базе PostgreSQL 16.11 в alembic_version записали неизвестную ревизию. Команда запуска завершилась ошибкой. В журнале migrate была диагностика без пароля и строки подключения. API не запустился.

После удаления тестовой таблицы на одноразовом стенде Alembic применил миграции. Сценарий проверил /health и /openapi.json, создал учебную запись через app.create_user, выполнил вход и проверил главную страницу и встроенный JavaScript на /payments. После создания друга выполнены docker compose down и docker compose up -d. В новой сессии список друзей совпал с созданной записью, включая идентификатор.

[Повторный прогон PR](https://github.com/Carpaccho/CountMeIn/actions/runs/49779240185) на ревизии 9648a76 проверил автоматическую сборку при запуске без предварительного docker compose build. Проверка docker compose port подтвердила привязку API к 127.0.0.1:8000. В docker inspect у контейнера db отсутствовали привязки портов хоста. Отказ миграции и сохранность друга проверены повторно.

Локально на Windows прошли pip check, Alembic upgrade head и check, Ruff и 78 тестов pytest. Docker на этой машине отсутствовал. Сборка и проверки контейнеров выполнялись в GitHub Actions без публикации образов.
