# Проверка CI

Локально на Python 3.12.1 в изолированном окружении выполнены pip check, alembic upgrade head и alembic check. Для PostgreSQL использованы временные схемы в разных базах.

Pytest выполнил 75 тестов без пропусков. Проверка pytest.xml прошла. В отдельной копии без .env и TEST_DATABASE_URL оба выбранных теста (транзакции и перезапуск) пропущены. Проверка XML вернула код 1, как и ожидалось.

Установка из requirements.txt повторена с нуля в новом venv. pip check не выявил конфликтов. В отдельной локальной копии тестов API ожидание HTTP 201 для /health дало 1 failed, 1 passed. После восстановления 200 получено 2 passed. В обоих случаях создан JUnit XML.

## GitHub Actions, 16 декабря 2026

В [PR № 1](https://github.com/Carpaccho/CountMeIn/pull/1) тест test_health_and_docs намеренно ожидал HTTP 201 для GET /health. Сервер вернул 200. После восстановления ожидания 200 итоговое дерево совпало с версией до демонстрации. В main вошёл один коммит с исправленной версией.

| Событие | Коммит | Пройдено | Падения | Пропуски |
| --- | --- | ---: | ---: | ---: |
| [PR с ошибкой](https://github.com/Carpaccho/CountMeIn/actions/runs/49775686967) | 4c4e364 | 74 | 1 | 0 |
| [PR после исправления](https://github.com/Carpaccho/CountMeIn/actions/runs/49775956231) | 35e9916 | 75 | 0 | 0 |
| [Push в main](https://github.com/Carpaccho/CountMeIn/actions/runs/49776204035) | baca144 | 75 | 0 | 0 |

Сводка получена из pytest.xml трёх скачанных артефактов pytest-results. Оба успешных отчёта повторно прошли check_junit.py. Gitleaks 8.24.3 проверил журналы и XML всех трёх запусков без находок.
