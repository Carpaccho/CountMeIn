# CountMeIn — проверка критериев DevOps

| № | Критерий | Доказательства и статус |
| --- | --- | --- |
| 1 | Публичный Git | [Репозиторий](https://github.com/Carpaccho/CountMeIn) и [проверенная ревизия приложения](https://github.com/Carpaccho/CountMeIn/tree/64fb2080862075b263b3d70e856646b6669b40e9) доступны без входа. |
| 2 | Секреты | [.gitignore](.gitignore), [.env.example](.env.example), [сканирование](docs/evidence/stage-1.md). Ожидается снимок Settings → Secrets and variables → Actions без значений. |
| 3 | Инструкция | [Запуск и миграции](README.md#локальный-запуск), [учётная запись](README.md#вход-в-countmein) |
| 4 | HTTP | [Примеры curl](README.md#проверка-http), [результаты](docs/evidence/stage-1.md), [публичные маршруты](tests/test_api.py), [друзья](tests/test_friends.py) |
| 5 | CI | [Workflow](.github/workflows/ci.yml), [падение PR](https://github.com/Carpaccho/CountMeIn/actions/runs/49775686967), [исправление PR](https://github.com/Carpaccho/CountMeIn/actions/runs/49775956231), [push в main](https://github.com/Carpaccho/CountMeIn/actions/runs/49776204035), [сводка тестов](docs/evidence/stage-2.md) |
| 6 | Статический анализ | Этап 3 |
| 7 | Compose | Этап 4 |
| 8 | Образ | Этапы 5 и 6 |
| 9 | Мониторинг | Этап 6 |
| 10 | Нагрузка | Этап 7 |
