# CountMeIn — проверка критериев DevOps

| № | Критерий | Доказательства и статус |
| --- | --- | --- |
| 1 | Публичный Git | [Репозиторий](https://github.com/Carpaccho/CountMeIn) доступен без входа. [Ревизия приложения](https://github.com/Carpaccho/CountMeIn/tree/8ef516bd561579543e820a62e3e4d5992bbbce23) проверена локально, публичная ссылка требует проверки после отправки. |
| 2 | Секреты | [.gitignore](.gitignore), [.env.example](.env.example), [сканирование](docs/evidence/stage-1.md). Ожидается снимок Settings → Secrets and variables → Actions без значений. |
| 3 | Инструкция | [Запуск и миграции](README.md#локальный-запуск), [учётная запись](README.md#вход-в-countmein) |
| 4 | HTTP | [Примеры curl](README.md#проверка-http), [результаты](docs/evidence/stage-1.md), [публичные маршруты](tests/test_api.py), [друзья](tests/test_friends.py) |
| 5 | CI | Этап 2 |
| 6 | Статический анализ | Этап 3 |
| 7 | Compose | Этап 4 |
| 8 | Образ | Этапы 5 и 6 |
| 9 | Мониторинг | Этап 6 |
| 10 | Нагрузка | Этап 7 |
