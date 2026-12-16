# CountMeIn — проверка критериев DevOps

| № | Критерий | Доказательства и статус |
| --- | --- | --- |
| 1 | Публичный Git | [Репозиторий](https://github.com/Carpaccho/CountMeIn) и [проверенная ревизия приложения](https://github.com/Carpaccho/CountMeIn/tree/64fb2080862075b263b3d70e856646b6669b40e9) доступны без входа. |
| 2 | Секреты | [.gitignore](.gitignore), [.env.example](.env.example), [сканирование](docs/evidence/stage-1.md). Ожидается снимок Settings → Secrets and variables → Actions без значений. |
| 3 | Инструкция | [Запуск и миграции](README.md#локальный-запуск), [учётная запись](README.md#вход-в-countmein) |
| 4 | HTTP | [Примеры curl](README.md#проверка-http), [результаты](docs/evidence/stage-1.md), [публичные маршруты](tests/test_api.py), [друзья](tests/test_friends.py) |
| 5 | CI | [Workflow](.github/workflows/ci.yml), [падение PR](https://github.com/Carpaccho/CountMeIn/actions/runs/49775686967), [исправление PR](https://github.com/Carpaccho/CountMeIn/actions/runs/49775956231), [push в main](https://github.com/Carpaccho/CountMeIn/actions/runs/49776204035), [сводка тестов](docs/evidence/stage-2.md) |
| 6 | Статический анализ | [Конфигурация Ruff](ruff.toml), [исходные 11 замечаний](docs/evidence/ruff-before.md), [исключение F401](README.md#статический-анализ), [падение PR](https://github.com/Carpaccho/CountMeIn/actions/runs/49777416094), [исправление](https://github.com/Carpaccho/CountMeIn/actions/runs/49777647510), [Ruff в main](https://github.com/Carpaccho/CountMeIn/actions/runs/49777849133) |
| 7 | Compose | [Конфигурация](docker-compose.yml), [запуск и остановка](README.md#запуск-через-docker-compose), [проверка сборки и перезапуска](docs/evidence/stage-4.md), [Actions в main](https://github.com/Carpaccho/CountMeIn/actions/runs/49779540863) |
| 8 | Образ | [Git v1.0.0](https://github.com/Carpaccho/CountMeIn/tree/v1.0.0), [GHCR](https://github.com/Carpaccho/CountMeIn/pkgs/container/countmein), [теги, SHA и digest](#выпуск-v100), [анонимный запуск](https://github.com/Carpaccho/CountMeIn/actions/runs/49781527364). Выпуск с метриками запланирован на этапе 6. |
| 9 | Мониторинг | Этап 6 |
| 10 | Нагрузка | Этап 7 |

## Выпуск v1.0.0

- [Коммит](https://github.com/Carpaccho/CountMeIn/commit/697e728ffa6294139bd3228532d7dc8c04b190f3) и метка org.opencontainers.image.revision совпадают — `697e728ffa6294139bd3228532d7dc8c04b190f3`.
- Образ Linux amd64 — `ghcr.io/carpaccho/countmein`.
- Теги — `v1.0.0` и `sha-697e728ffa6294139bd3228532d7dc8c04b190f3`.
- Digest обоих тегов — `sha256:9537ac819b7fb72be2b61ce063ecd25d78dc5e7374a7311e386ce6a24b6f6986`.

16 декабря 2026 года [CI для коммита выпуска](https://github.com/Carpaccho/CountMeIn/actions/runs/49781237403) проверил сборку из исходников и запуск готового образа. [Ручной выпуск](https://github.com/Carpaccho/CountMeIn/actions/runs/49781527364) выполнен из чистой копии тега. Перед публикацией образ прошёл проверку Compose. После публикации отдельный исполнитель с пустой конфигурацией Docker загрузил образ по digest и сверил оба тега. Проверка подтвердила, что api и migrate используют один ID образа при запуске с --no-build. Прошли проверки /health, /openapi.json, входа, /api/v1/friends и сохранности друга после перезапуска.

[Инструкция запуска по digest](README.md#запуск-из-ghcr) · [Сценарий проверки](tests/compose_smoke.py) · [Процедура выпуска](.github/workflows/release.yml)
