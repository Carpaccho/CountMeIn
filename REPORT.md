# Проверка DevOps-части CountMeIn

Ниже собраны ссылки и результаты проверок по десяти критериям. Основные проверки запускались локально, а CI и публикация образов — в GitHub Actions.

| № | Что проверялось | Где это посмотреть |
| --- | --- | --- |
| 1 | Публичный репозиторий | [Репозиторий](https://github.com/Carpaccho/CountMeIn) и [проверенная ревизия](https://github.com/Carpaccho/CountMeIn/tree/64fb2080862075b263b3d70e856646b6669b40e9) |
| 2 | Секреты | [.gitignore](.gitignore), [.env.example](.env.example), [итоговый аудит](docs/evidence/stage-8.md) |
| 3 | Инструкция запуска | [Запуск и миграции](README.md#локальный-запуск), [создание пользователя](README.md#вход-в-countmein) |
| 4 | HTTP и REST API | [Примеры curl](README.md#проверка-http), [результаты](docs/evidence/stage-1.md), [тесты API](tests/test_api.py), [тесты друзей](tests/test_friends.py) |
| 5 | CI | [Workflow](.github/workflows/ci.yml), [ошибка PR](https://github.com/Carpaccho/CountMeIn/actions/runs/49775686967), [исправленный PR](https://github.com/Carpaccho/CountMeIn/actions/runs/49775956231), [успешный push](https://github.com/Carpaccho/CountMeIn/actions/runs/49776204035), [сводка](docs/evidence/stage-2.md) |
| 6 | Ruff | [Настройки](ruff.toml), [исходные замечания](docs/evidence/ruff-before.md), [исправление](https://github.com/Carpaccho/CountMeIn/actions/runs/49777647510), [проверка main](https://github.com/Carpaccho/CountMeIn/actions/runs/49777849133) |
| 7 | Docker Compose | [Конфигурация](docker-compose.yml), [запуск](README.md#запуск-через-docker-compose), [проверка сборки](docs/evidence/stage-4.md), [CI](https://github.com/Carpaccho/CountMeIn/actions/runs/49779540863) |
| 8 | Публикация образа | [GHCR](https://github.com/Carpaccho/CountMeIn/pkgs/container/countmein), [v1.0.0](#выпуск-v100), [v1.1.0](#выпуск-v110) |
| 9 | Prometheus и Grafana | [Prometheus](prometheus.yml), [настройка Grafana](grafana/provisioning/), [дашборд](grafana/dashboards/), [снимок](docs/evidence/grafana-v1.1.0.png), [живая проверка](README.md#демонстрация-мониторинга) |
| 10 | Нагрузочный тест | [JMeter-сценарий](load/countmein.jmx), [как повторить](load/README.md), [JTL](docs/evidence/stage-7/samples.jtl), [результаты](docs/evidence/stage-7/summary.csv), [снимок Grafana](docs/evidence/stage-7/grafana.png) |

Проверка локальных ссылок, публичных страниц и tracked-файлов описана в [доказательстве этапа 8](docs/evidence/stage-8.md).

## Выпуск v1.0.0

- [Коммит выпуска](https://github.com/Carpaccho/CountMeIn/commit/697e728ffa6294139bd3228532d7dc8c04b190f3) совпадает с меткой `org.opencontainers.image.revision`.
- Образ: `ghcr.io/carpaccho/countmein`.
- Теги: `v1.0.0` и `sha-697e728ffa6294139bd3228532d7dc8c04b190f3`.
- Digest: `sha256:9537ac819b7fb72be2b61ce063ecd25d78dc5e7374a7311e386ce6a24b6f6986`.

CI собрал образ, проверил Compose и затем запустил опубликованный образ без пересборки. В проверке были `/health`, `/openapi.json`, вход, список друзей и сохранение друга после перезапуска.

[Запуск по digest](README.md#запуск-из-ghcr) · [Сценарий проверки](tests/compose_smoke.py) · [Workflow выпуска](.github/workflows/release.yml)

## Выпуск v1.1.0

[Тег v1.1.0](https://github.com/Carpaccho/CountMeIn/tree/v1.1.0) · [CI](https://github.com/Carpaccho/CountMeIn/actions/runs/49783928335) · [публикация и проверка](https://github.com/Carpaccho/CountMeIn/actions/runs/49784448814)

- Коммит и метка образа: `53d469a5f8ac47e2da30cca512e8254171d05f65`.
- Теги GHCR: `v1.1.0` и `sha-53d469a5f8ac47e2da30cca512e8254171d05f65`.
- Digest: `sha256:d030230427ba9e57c0931c587cc914d9eb8dd944e738afc556c3cf42e89d17a6`.

Образ загрузили из GHCR без авторизации. Службы `api` и `migrate` использовали один образ. После запуска проверены панели Grafana, запрос без cookie с кодом 401, запрос с cookie с кодом 200, а также перезапуск API с изменением `up` с 1 на 0 и обратно.

[Снимок Grafana](docs/evidence/grafana-v1.1.0.png) сделан 16 декабря 2026 года с 11:21:01 до 11:23:01 UTC. За этот короткий функциональный прогон получилось 26 запросов, 6 ответов 4xx и 0 ответов 5xx.

## Нагрузка на v1.1.0

Замер выполнен 16 декабря 2026 года с 16:00:37 до 16:03:37 по Москве. Стенд работал на Windows 10, Docker Desktop через WSL, 4 процессорах и 3,77 ГиБ памяти для Docker. Версии и точные границы записаны в [run.txt](docs/evidence/stage-7/run.txt).

Перед нагрузкой я проверил полный сценарий: отказ без сессии, вход, добавление друга, создание платежа, подтверждение, решение симулятора и чтение завершённого платежа. Платёж перешёл в `completed`. Пробный запуск одним пользователем дал 43 запроса без ошибок.

Основной запуск состоял из 5 пользователей, разгона 30 секунд и трёх минут работы с паузой 1 секунда между циклами.

| Маршрут | Запросы | RPS | Среднее | p95 | Максимум | Ошибки |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `/health` | 822 | 4,567 | 27 мс | 64 мс | 419 мс | 0 |
| `/api/v1/friends` | 822 | 4,567 | 55 мс | 121 мс | 622 мс | 0 |

Всего JMeter получил 1644 успешных ответа. На этом стенде и при таком количестве пользователей ошибок не было. Максимальную производительность отдельно не искал.

Grafana за тот же интервал показала `up=1`, а доли 4xx и 5xx были равны нулю. Prometheus насчитал для `/health` примерно на 33 запроса больше из-за Docker healthcheck. Полная сверка есть в [comparison.csv](docs/evidence/stage-7/comparison.csv).

## Итог

Все десять критериев закрыты. Для запуска преподавателем достаточно клонировать репозиторий, выполнить инструкции в [README](README.md#запуск-через-docker-compose) и открыть ссылки из таблицы выше.
