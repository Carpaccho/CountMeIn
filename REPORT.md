# CountMeIn — проверка критериев DevOps

| № | Критерий | Доказательства и статус |
| --- | --- | --- |
| 1 | Публичный Git | [Репозиторий](https://github.com/Carpaccho/CountMeIn) и [проверенная ревизия приложения](https://github.com/Carpaccho/CountMeIn/tree/64fb2080862075b263b3d70e856646b6669b40e9) доступны без входа. |
| 2 | Секреты | [.gitignore](.gitignore), [.env.example](.env.example), [сканирование и итоговый аудит](docs/evidence/stage-8.md). Ожидается снимок Settings → Secrets and variables → Actions без значений. |
| 3 | Инструкция | [Запуск и миграции](README.md#локальный-запуск), [учётная запись](README.md#вход-в-countmein) |
| 4 | HTTP | [Примеры curl](README.md#проверка-http), [результаты](docs/evidence/stage-1.md), [публичные маршруты](tests/test_api.py), [друзья](tests/test_friends.py) |
| 5 | CI | [Workflow](.github/workflows/ci.yml), [падение PR](https://github.com/Carpaccho/CountMeIn/actions/runs/49775686967), [исправление PR](https://github.com/Carpaccho/CountMeIn/actions/runs/49775956231), [push в main](https://github.com/Carpaccho/CountMeIn/actions/runs/49776204035), [сводка тестов](docs/evidence/stage-2.md) |
| 6 | Статический анализ | [Конфигурация Ruff](ruff.toml), [исходные 11 замечаний](docs/evidence/ruff-before.md), [исключение F401](README.md#статический-анализ), [падение PR](https://github.com/Carpaccho/CountMeIn/actions/runs/49777416094), [исправление](https://github.com/Carpaccho/CountMeIn/actions/runs/49777647510), [Ruff в main](https://github.com/Carpaccho/CountMeIn/actions/runs/49777849133) |
| 7 | Compose | [Конфигурация](docker-compose.yml), [запуск и остановка](README.md#запуск-через-docker-compose), [проверка сборки и перезапуска](docs/evidence/stage-4.md), [Actions в main](https://github.com/Carpaccho/CountMeIn/actions/runs/49779540863) |
| 8 | Образ | [GHCR](https://github.com/Carpaccho/CountMeIn/pkgs/container/countmein), [первый выпуск v1.0.0](#выпуск-v100), [версия с метриками v1.1.0 и digest для JMeter](#выпуск-v110) |
| 9 | Мониторинг | [Prometheus](prometheus.yml), [источник данных и загрузка панелей](grafana/provisioning/), [дашборд](grafana/dashboards/), [снимок Grafana](docs/evidence/grafana-v1.1.0.png), [живая демонстрация](README.md#демонстрация-мониторинга), [проверка доступности](tests/compose_smoke.py) |
| 10 | Нагрузка | [Сценарий JMeter](load/countmein.jmx) · [Методика и команда](load/README.md) · [JTL](docs/evidence/stage-7/samples.jtl) · [Таблица](docs/evidence/stage-7/summary.csv) · [Grafana](docs/evidence/stage-7/grafana.png) · [Разбор](#нагрузка-на-v110) |

Проверка документации, публичных ссылок, секретов и чистого Compose-развёртывания описана в [доказательстве этапа 8](docs/evidence/stage-8.md).

## Выпуск v1.0.0

- [Коммит](https://github.com/Carpaccho/CountMeIn/commit/697e728ffa6294139bd3228532d7dc8c04b190f3) и метка org.opencontainers.image.revision совпадают — `697e728ffa6294139bd3228532d7dc8c04b190f3`.
- Образ Linux amd64 — `ghcr.io/carpaccho/countmein`.
- Теги — `v1.0.0` и `sha-697e728ffa6294139bd3228532d7dc8c04b190f3`.
- Digest обоих тегов — `sha256:9537ac819b7fb72be2b61ce063ecd25d78dc5e7374a7311e386ce6a24b6f6986`.

16 декабря 2026 года [CI для коммита выпуска](https://github.com/Carpaccho/CountMeIn/actions/runs/49781237403) проверил сборку из исходников и запуск готового образа. [Ручной выпуск](https://github.com/Carpaccho/CountMeIn/actions/runs/49781527364) выполнен из чистой копии тега. Перед публикацией образ прошёл проверку Compose. После публикации отдельный исполнитель с пустой конфигурацией Docker загрузил образ по digest и сверил оба тега. Проверка подтвердила, что api и migrate используют один ID образа при запуске с --no-build. Прошли проверки /health, /openapi.json, входа, /api/v1/friends и сохранности друга после перезапуска.

[Инструкция запуска по digest](README.md#запуск-из-ghcr) · [Сценарий проверки](tests/compose_smoke.py) · [Процедура выпуска](.github/workflows/release.yml)

## Выпуск v1.1.0

[Git-тег v1.1.0](https://github.com/Carpaccho/CountMeIn/tree/v1.1.0) · [CI](https://github.com/Carpaccho/CountMeIn/actions/runs/49783928335) · [Публикация и проверка](https://github.com/Carpaccho/CountMeIn/actions/runs/49784448814)

- Ревизия и метка org.opencontainers.image.revision — `53d469a5f8ac47e2da30cca512e8254171d05f65`.
- Теги GHCR — `v1.1.0` и `sha-53d469a5f8ac47e2da30cca512e8254171d05f65`.
- Digest для [запуска из GHCR](README.md#запуск-из-ghcr) и последующего теста JMeter — `sha256:d030230427ba9e57c0931c587cc914d9eb8dd944e738afc556c3cf42e89d17a6`.
- Полный адрес — `ghcr.io/carpaccho/countmein@sha256:d030230427ba9e57c0931c587cc914d9eb8dd944e738afc556c3cf42e89d17a6`.

На отдельном исполнителе GitHub Actions образ загружен из GHCR без авторизации по digest. Обе службы api и migrate использовали один образ без пересборки. Prometheus и Grafana стартовали с пустыми томами. Проверены запросы всех девяти панелей. Контрольные запросы списка друзей без cookie вернули 401, с cookie — 200. После остановки только API значение up изменилось с 1 на 0, после запуска вернулось к 1. Повторное чтение списка друзей подтвердило доступ к PostgreSQL.

[Снимок Grafana для v1.1.0](docs/evidence/grafana-v1.1.0.png) охватывает 16 декабря 2026 года с 11:21:01 до 11:23:01 UTC. Панели показывают оценку в 26 запросов, 6 ответов 4xx и 0 ответов 5xx. Доли вычислены до округления. Данные получены при функциональной проверке мониторинга. Итоги нагрузочного теста приведены ниже.
## Нагрузка на v1.1.0

16 декабря 2026 года, 16:00:37–16:03:37 МСК (13:00:37–13:03:37 UTC). Локальный стенд Windows 10, 4 логических процессора, 7,89 ГиБ физической памяти. Движку Docker через WSL доступны 4 процессора и 3,77 ГиБ памяти. [Версии, digest и точные границы окна](docs/evidence/stage-7/run.txt).

В изолированном проекте запрос списка друзей без сессии вернул 401. После входа созданы друг и платёж, выполнены подтверждение и решение симулятора, повторное чтение платежа вернуло completed. Пробный поток выполнил 43 запроса без ошибок. В основном прогоне после разгона работали 5 потоков с секундной паузой между циклами.

| Маршрут | Запросы | RPS | Среднее, мс | p95, мс | Максимум, мс | Ошибки |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| /health | 822 | 4,567 | 27,01 | 64 | 419 | 0 (0%) |
| /api/v1/friends | 822 | 4,567 | 54,55 | 121 | 622 | 0 (0%) |

За 180 секунд JMeter зарегистрировал 1644 ответа HTTP 200 с ожидаемым JSON. На заданном профиле список друзей, который требует сессии и обращения к PostgreSQL, имел p95 121 мс. Это измерение одного локального стенда при одном профиле нагрузки. Максимальная пропускная способность не измерялась.

На снимке Grafana доступность API равна 1, доли 4xx и 5xx равны нулю. За тот же интервал Prometheus оценил прирост счётчика для /health в 854,74 (+32,74 к JMeter), для списка друзей — в 823,89 (+1,89). В /health входят также проверки контейнера примерно каждые 5 секунд. Дробные значения возникают при экстраполяции между опросами. JMeter относит запрос к окну по клиентскому времени начала, сервер увеличивает счётчик после обработки. Графики RPS и задержек используют скользящее окно, а клиентский p95 рассчитан отдельно по каждому маршруту за все три минуты. [Сверка счётчиков](docs/evidence/stage-7/comparison.csv).
