# CountMeIn

CountMeIn — учебный сервис совместной оплаты. QR-код заменяет текстовая строка. Камера не используется, запросы в банки не отправляются, реальные деньги не списываются.

За основу взят [учебный MVP CountMeIn](./docs/ACCEPTANCE.md), разработанный в этом репозитории в восемь этапов до коммита `ef1a09c`. На первом этапе DevOps расширены проверки HTTP, добавлены примеры curl и [отчёт о проверках](./REPORT.md).

## Документы проекта

- [Техническое задание](./TECHNICAL_SPEC.md)
- [Архитектурные решения](./docs/DECISIONS.md)
- [План реализации MVP](./IMPLEMENTATION_PLAN.md)
- [Приёмка архитектурного MVP](./docs/ACCEPTANCE.md)
- [Техническое задание по DevOps](./DEVOPS_SPEC.md)
- [План работ по DevOps](./DEVOPS_PLAN.md)

## Запуск через Docker Compose

Нужны Docker с Linux-контейнерами и BuildKit, современный Docker Compose и свободный порт 8000. Python и PostgreSQL на хосте не требуются. Выполняйте команды из корня репозитория.

Сервисы образуют локальный стенд с одной базой данных.

```text
browser/curl ──127.0.0.1:8000──> api ──db:5432──> db (pgdata)
                                      ^
                                      │ migrate (одноразовый контейнер)
prometheus ──api:8000/metrics       grafana ──prometheus:9090
127.0.0.1:9090                       127.0.0.1:3000
```

API и инструменты мониторинга опубликованы только на loopback. Контейнер `migrate` применяет Alembic до запуска API. Именованный том `pgdata` сохраняет данные при обычном `down`.

Один раз скопируйте [.env.compose.example](.env.compose.example) в `.env.compose`. Задайте уникальный случайный POSTGRES_PASSWORD. В PowerShell можно создать файл с паролем без вывода значения на экран.

```powershell
if (Test-Path .env.compose) { throw 'Файл .env.compose уже существует' }
$bytes = New-Object byte[] 32
$rng = [Security.Cryptography.RandomNumberGenerator]::Create()
try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
(Get-Content .env.compose.example) -replace '^POSTGRES_PASSWORD=$', ('POSTGRES_PASSWORD=' + [Convert]::ToBase64String($bytes)) |
    Set-Content .env.compose -Encoding ascii
Remove-Variable bytes
docker compose config --quiet
```

Для локального HTTP оставьте COOKIE_SECURE=false. PAYMENT_TTL_SECONDS задаёт срок подтверждения в секундах. Сохраните файл вне Git и не публикуйте полный вывод `docker compose config`. PostgreSQL применяет пароль при создании пустого тома. Изменение файла само по себе не меняет пароль существующей роли. Локальный DATABASE_URL из .env не используется. Контейнеры приложения формируют переменную DATABASE_URL с адресом db:5432.

Запуск из исходников, включая первую сборку и миграции, выполняется одной командой.

```powershell
docker compose up -d
```

Для совместимого клиента с отдельным исполняемым файлом используется `docker-compose up -d`. После изменения исходников выполните `docker compose up -d --build`.

```powershell
docker compose ps -a
docker compose logs migrate
curl.exe -fsS http://127.0.0.1:8000/health
docker compose run --rm --no-deps api python -m app.create_user alice "Алиса"
```

Дождитесь состояния healthy у db и api. Контейнер migrate должен завершиться с кодом 0. При ошибке проверьте журнал migrate, доступ к БД и ревизии Alembic, устраните причину и повторите запуск. API слушает только 127.0.0.1 на хосте. Порт БД наружу не открыт.

При создании пользователя дважды введите пароль. Войдите на [главной странице](http://127.0.0.1:8000/), добавьте друга и проверьте [HTTP](#проверка-http). Штатная остановка сохраняет именованный том pgdata.

```powershell
docker compose down
docker compose up -d
```

После повторного входа друг останется в списке. Повторно создавать пользователя не нужно. Для автоматической проверки на машине с Python 3.12 и Docker освободите порт 8000 и выполните `python tests/compose_smoke.py`. Скрипт создаёт отдельный проект со случайным именем, проверяет отказ миграции и сохранность записи, затем удаляет только свой тестовый том.

### Диагностика стенда

Проверяйте занятые порты до запуска и состояние контейнеров после него.

```powershell
Get-NetTCPConnection -State Listen -LocalPort 8000,9090,3000 -ErrorAction SilentlyContinue
docker compose ps -a
docker compose logs --tail=100 migrate
docker compose logs --tail=100 api
curl.exe -fsS http://127.0.0.1:8000/health
curl.exe -fsS http://127.0.0.1:8000/metrics | Select-String 'countmein_http_requests_total'
```

Если порт занят, остановите только процесс или стенд, которому он принадлежит. Если `migrate` завершился с ошибкой, исправьте подключение к PostgreSQL или ревизию Alembic и повторите `docker compose up -d`. Если `/health` отвечает, а метрик нет, проверьте `docker compose logs api`, затем состояние цели на странице Prometheus. Не публикуйте вывод с переменными окружения или паролями.

## Мониторинг

После запуска Compose откройте [дашборд CountMeIn](http://127.0.0.1:3000/d/countmein/http) и [цели Prometheus](http://127.0.0.1:9090/targets). Для запуска из GHCR выберите версию с метриками начиная с v1.1.0. Для ручной проверки нужны свободные порты 8000, 9090 и 3000. Все три доступны только на loopback. Grafana разрешает локальный просмотр без входа. Не открывайте эти порты в интернет.

Prometheus опрашивает api:8000/metrics каждые 5 секунд с таймаутом 3 секунды. [Источник данных](grafana/provisioning/datasources/prometheus.yml) и [дашборд](grafana/dashboards/countmein.json) загружаются автоматически. Время указано в UTC, по умолчанию видны последние 5 минут с обновлением каждые 5 секунд.

| Панель | Интерпретация |
| --- | --- |
| Всего запросов | Оценка прироста счётчиков за выбранный период с округлением. Prometheus экстраполирует границы интервала и учитывает сброс при перезапуске. |
| Ответы и доли 4xx и 5xx | Для каждого класса показаны количество и процент от всех ответов за выбранный период. При наличии трафика и отсутствии ошибок показан ноль. Без запросов доля не определена. |
| Запросы в секунду | Средняя скорость за скользящую минуту по активным шаблонам маршрутов. Включает проверки /health из Compose. Запросы к /metrics исключены. |
| p50 и p95 | Оценка в миллисекундах по гистограмме всех маршрутов за минуту от входа в middleware до получения заголовков ответа. Сетевое время клиента сюда не входит. |
| Цель API | Последнее значение up и история опросов. 1 означает успешный сбор метрик, 0 означает ошибку опроса. |

Для вычисления скорости и прироста нужны хотя бы два наблюдения одной серии. Если данных недостаточно, возможны прочерк, No data или разрыв графика. Пустая выборка задержек не означает нулевую задержку. Запросы без совпавшего маршрута объединены в unknown. Идентификаторы платежей, параметры запроса, cookie и тела запросов в метки не попадают.

### Демонстрация мониторинга

1. Дождитесь up=1. Выполните в PowerShell следующий цикл. Для запроса без cookie ожидается 401. Интервал между запросами позволяет увидеть прирост после первого опроса.

   ```powershell
   1..16 | ForEach-Object {
       curl.exe -sS -o NUL -w "%{http_code}\n" http://127.0.0.1:8000/health
       curl.exe -sS -o NUL -w "%{http_code}\n" http://127.0.0.1:8000/api/v1/friends
       Start-Sleep -Seconds 1
   }
   ```

2. Убедитесь, что изменились RPS, число и доля 4xx. Выполните `docker compose stop api`. Дождитесь up=0, оставьте API остановленным ещё 10 секунд.
3. Выполните `docker compose start api`, дождитесь up=1. В режиме GHCR добавляйте `@files` после `docker compose` в обеих командах.
4. Проверьте [вход и запрос списка друзей с cookie](#проверка-http). Это проверяет доступ к PostgreSQL. /health показывает работу процесса, а up показывает доступность /metrics.

## Запуск из GHCR

Подготовьте .env.compose по инструкции выше и остановите предыдущий стенд. Выберите digest из [отчёта](REPORT.md). Для Linux amd64 на PowerShell выполните команды ниже, подставив полный digest вместе с префиксом sha256. Авторизация для публичного пакета не нужна.

```powershell
$digest = Read-Host 'Digest из REPORT.md'
if ($digest -cnotmatch '^sha256:[0-9a-f]{64}$') { throw 'Неверный digest' }
$env:COUNTMEIN_IMAGE = "ghcr.io/carpaccho/countmein@$digest"
$files = @('-f', 'docker-compose.yml', '-f', 'compose.release.yml')
docker pull $env:COUNTMEIN_IMAGE
docker image inspect --format '{{json .Config.Labels}}' $env:COUNTMEIN_IMAGE
docker compose @files up -d --no-build
docker compose @files ps -a
docker compose @files run --rm --no-deps api python -m app.create_user alice "Алиса"
```

Сравните org.opencontainers.image.revision с SHA из отчёта. Создавайте пользователя только для новой базы. Проверьте [HTTP](#проверка-http). Для остановки выполните `docker compose @files down`. Обе конфигурации используют один том в одном проекте Compose.

## Ручной выпуск

В чистой копии main выберите свободный Git-тег и убедитесь, что в GHCR свободны теги версии и sha-<полный SHA>. В PowerShell с настроенным GitHub CLI выполните следующие команды.

```powershell
git fetch origin --tags
$sha = git rev-parse origin/main
$version = Read-Host 'Свободная версия vMAJOR.MINOR.PATCH'
if (git status --porcelain) { throw 'Есть локальные изменения' }
if ((gh run list --workflow ci.yml --branch main --event push --commit $sha -L 1 --json conclusion --jq '.[0].conclusion') -ne 'success') { throw 'Нет успешного CI' }
git tag $version $sha
if ($LASTEXITCODE) { throw 'Тег не создан' }
git push origin "refs/tags/$version"
if ($LASTEXITCODE) { throw 'Тег не отправлен' }
gh workflow run release.yml --ref main -f "version=$version"
```

[Release](.github/workflows/release.yml) проверяет CI для коммита тега, собирает и тестирует один образ и публикует его с двумя тегами. Не переназначайте выпущенные теги. При первом выпуске откройте публичное чтение пакета в GitHub Packages. Если проверка anonymous завершилась до открытия доступа, повторите только неуспешную задачу. На отдельном исполнителе она проверяет digest обоих тегов, метку ревизии и запуск без сборки. Запишите ссылки и digest в REPORT.md.

## Локальный запуск

Нужны Python 3.12 и запущенный PostgreSQL с клиентской утилитой `createdb` в PATH. Зависимости приложения и pytest перечислены в `requirements.txt`. Для проверки перезапуска нужен curl, для браузерного теста — Microsoft Edge и Playwright. В PowerShell из корня проекта выполните команды ниже. Создание баз выполняется один раз под ролью PostgreSQL с правом CREATEDB. Если базы уже созданы администратором, пропустите обе команды createdb.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
createdb countmein
createdb countmein_test
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

До запуска следующих команд укажите в локальном `.env` адреса баз с нужными параметрами доступа. По умолчанию используется текущий пользователь ОС. Формат URL — `postgresql+psycopg://user:password@localhost:5432/countmein`. Переменные окружения имеют приоритет над файлом.

| Переменная | Назначение |
| --- | --- |
| `DATABASE_URL` | Основная база приложения |
| `TEST_DATABASE_URL` | Отдельная база с суффиксом `_test` для тестов. Используйте пустую базу без ценных данных |
| `COOKIE_SECURE` | `false` для локального HTTP, `true` для обязательного HTTPS |
| `PAYMENT_TTL_SECONDS` | Время на подтверждение новых платежей в секундах, по умолчанию 900 |

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic check
.\.venv\Scripts\python.exe -m pytest -q -rs
.\.venv\Scripts\python.exe -m uvicorn app.main:app --no-access-log
```

Откройте [Swagger UI](http://127.0.0.1:8000/docs) или [health](http://127.0.0.1:8000/health). Health проверяет только работу приложения и возвращает `{"status":"ok"}`. Ошибки имеют вид `{"error":{"code":"http_404","message":"Not Found"}}`. Собственный журнал приложения пишет JSON с методом, шаблоном маршрута и статусом. Флаг `--no-access-log` отключает дублирующий журнал Uvicorn с полным URL.

Без `TEST_DATABASE_URL` pytest пропускает интеграционные тесты. Тест перезапуска также пропускается без curl. Ключ `-rs` показывает причины пропусков. Браузерный тест запускается отдельно. Для остановки сервера нажмите Ctrl+C.

## Непрерывная интеграция

[GitHub Actions](.github/workflows/ci.yml) проверяет push в main и PR в main с правами чтения. На временном исполнителе Ubuntu используются Python 3.12 и PostgreSQL 16. Доступ без пароля разрешён только для одноразового сервиса CI с портом на loopback. Основная база countmein создаётся при запуске сервиса, countmein_test — после проверки готовности.

Для повтора после локальной установки зависимостей и настройки обеих баз выполните в PowerShell следующие команды. Остановитесь при первой ошибке.

```powershell
curl.exe --version
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic check
.\.venv\Scripts\python.exe -m pytest -q -rs --junitxml=pytest.xml
.\.venv\Scripts\python.exe check_junit.py
```

CI сохраняет pytest.xml в артефакте `pytest-results`, в том числе при падении теста. Проверка [JUnit](check_junit.py) запрещает пропуски и требует присутствия тестов миграций с транзакциями и перезапуска. Для отрицательной проверки используйте копию без .env и TEST_DATABASE_URL. Pytest пропустит интеграционные тесты, а проверка XML завершится ошибкой. Сценарий Edge/Playwright запускается отдельно локально.

## Статический анализ

Установите зависимости из requirements.txt и активируйте окружение Python 3.12. Локально и в GitHub Actions используется одна команда.

```powershell
ruff check app tests migrations
```

Без активации в PowerShell выполните `.\.venv\Scripts\python.exe -m ruff check app tests migrations`. Если в системе задан PYTHONPATH с глобальными пакетами, очистите его для текущего терминала командой `$env:PYTHONPATH = $null` перед установкой и проверками.

[ruff.toml](ruff.toml) фиксирует Ruff 0.17.7 и группы правил E4, E7, E9 (ошибки оформления и синтаксиса), F (Pyflakes), I (порядок импортов), UP (современный синтаксис Python). Диагностика содержит путь, строку, столбец и код правила. Единственное исключение F401 в [migrations/env.py](migrations/env.py) сохраняет импорт app.models, который регистрирует таблицы в Base.metadata для сравнения схем Alembic.

## Вход в CountMeIn

После миграций администратор создаёт постоянную учётную запись в отдельном терминале из корня проекта.

```powershell
.\.venv\Scripts\python.exe -m app.create_user alice "Алиса"
```

Дважды введите пароль в скрытом приглашении. В базе сохраняется хеш Argon2id. Передайте данные пользователю вне сервиса. Откройте [страницу входа](http://127.0.0.1:8000/), введите выданные данные и проверьте имя и логин. Кнопка «Выйти» отзывает сессию на сервере.

## Проверка HTTP

При работающем Uvicorn выполните в PowerShell. Каждый запрос должен вернуть HTTP 200. Для примера используйте учебную запись с паролем из символов ASCII.

```powershell
$base = 'http://127.0.0.1:8000'
curl.exe -fsS -i "$base/health"
# {"status":"ok"}
$schema = curl.exe -fsS "$base/openapi.json" | ConvertFrom-Json
$schema.paths.'/health'.get.operationId
# Непустой идентификатор операции GET /health

$jar = [IO.Path]::GetTempFileName()
try {
    $cred = Get-Credential -UserName alice -Message 'Учебная запись CountMeIn'
    @{username=$cred.UserName; password=$cred.GetNetworkCredential().Password} |
        ConvertTo-Json -Compress |
        curl.exe -fsS -c $jar -H 'Content-Type: application/json' --data-binary '@-' "$base/api/v1/auth/login"
    if ($LASTEXITCODE) { throw 'Ошибка входа' }
    curl.exe -fsS -i -b $jar "$base/api/v1/friends"
    # [] для новой записи
} finally {
    Remove-Item -LiteralPath $jar
    Remove-Variable cred -ErrorAction SilentlyContinue
}
```

В [Swagger UI](http://127.0.0.1:8000/docs) можно пройти тот же сценарий в одном браузере.

1. Вызовите `POST /api/v1/auth/login` с JSON-полями `username` и `password`. Успешный ответ содержит `id`, `username`, `display_name` и устанавливает cookie.
2. Выполните `GET /api/v1/auth/me` и сверьте профиль.
3. Вызовите `POST /api/v1/auth/logout`. После ответа 204 повторный запрос профиля должен вернуть 401.

Cookie действует 8 часов, имеет атрибуты HttpOnly и SameSite=Strict. Через HTTPS автоматически добавляется Secure. Для принудительного Secure задайте `COOKIE_SECURE=true`. Локально по HTTP оставьте false. База хранит только SHA-256 от случайного идентификатора сессии. Для изменяющих запросов браузера Origin должен совпадать с адресом сервиса. Клиентам без Origin нужен Content-Type application/json или заголовок `X-CSRF: 1`. При использовании прокси сохраняйте исходные схему и Host.

## Адресная книга

После входа на [главной странице](http://127.0.0.1:8000/) появится список друзей текущего пользователя.

Введите имя, например «Алиса», и учебный реквизит `demo-bank:friend-001`. Нажмите «Добавить». После обновления страницы запись сохранится. Для удаления нажмите «Удалить» и подтвердите действие. Другу не требуется аккаунт CountMeIn.

Имя после удаления пробелов по краям должно содержать от 1 до 100 символов. Реквизит начинается с `demo-bank:`, затем идут от 1 до 64 латинских букв, цифр, дефисов или знаков подчёркивания. Используйте только вымышленные данные.

| Метод и путь | Результат |
| --- | --- |
| `GET /api/v1/friends` | 200, собственные записи по имени |
| `POST /api/v1/friends` | 201, созданная запись. Пример тела — `{"name":"Алиса","payment_details":"demo-bank:friend-001"}` |
| `DELETE /api/v1/friends/{friend_id}` | 204 при удалении, 404 для чужой или отсутствующей записи |

Сервер определяет владельца по cookie-сессии. Для DELETE без Origin передайте заголовок `X-CSRF: 1`. Удаление друга из активной сессии возвращает 409. После завершения платежа имя и исходный UUID остаются в истории, а ссылка friend_id обнуляется.

## Симулированный QR и расчёт долей

Функции доступны в `app.payments`. Пример для Python из корня проекта использует условные UUID создателя и двух друзей.

```python
from uuid import UUID
from app.payments import Share, money, parse_qr, split_shares

qr = parse_qr("countmein://pay?merchant=cafe-demo&amount=1200.00&currency=RUB&ref=order-1001")
owner, first, last = (UUID(int=i) for i in range(1, 4))
shares = split_shares(qr.amount, owner, [first, last])
print([s.amount for s in shares])  # три доли по 400.00

custom = [Share(owner, money("600")), Share(first, money("350")), Share(last, money("250"))]
print(split_shares(qr.amount, owner, [first, last], custom))
```

- Текстовый QR содержит ровно по одному параметру `merchant`, `amount`, `currency` и `ref`. Пробелы внутри названия кодируются как `%20`. Ссылка на заказ из `ref` доступна в `qr.payment_reference`.
- Поддерживается RUB. Укажите сумму цифрами, при необходимости добавьте точку и одну или две цифры. Диапазон для PostgreSQL `NUMERIC(18, 2)` — от 0,01 до 9 999 999 999 999 999,99 рубля. В Python используются Decimal.
- Создатель идёт первым, затем друзья в порядке выбора. При равном делении целые копейки остатка добавляются к последней доле. Например, 100 рублей на троих дают 33,33 + 33,33 + 33,34.
- Явные доли задаются по UUID для всех участников, включая создателя. Каждая доля положительна, сумма должна совпасть с итогом до копейки. Ошибочные данные вызывают `ValueError`.
- Разбор строки и расчёт выполняются без записи в базу. Сохранение платежа выполняет API ниже.

## Платёжные сессии

### Оплата в браузере

Войдите на [главной странице](http://127.0.0.1:8000/), добавьте одного или двух друзей и откройте вкладку [Платежи](http://127.0.0.1:8000/payments).

Для трёх независимых сценариев скопируйте по одной строке в поле QR. Результат зависит от решений участников. Сам `ref` только различает заказы. Для повторной демонстрации замените использованные номера новыми.

| Сценарий | Строка QR |
| --- | --- |
| Все подтвердили | `countmein://pay?merchant=cafe-demo&amount=1200.00&currency=RUB&ref=order-1001` |
| Один участник отказался | `countmein://pay?merchant=cafe-demo&amount=1200.00&currency=RUB&ref=order-1002` |
| Не все успели подтвердить | `countmein://pay?merchant=cafe-demo&amount=1200.00&currency=RUB&ref=order-1003` |

1. Вставьте строку QR или нажмите «Подставить пример». Пример создаёт новый номер заказа при каждом нажатии.
2. Отметьте друзей. Создатель включён автоматически. Сервер покажет продавца, итог и доли через `POST /api/v1/payments/preview`. Предварительный расчёт не создаёт записей в БД.
3. Оставьте «Поровну» или выберите «Вручную». Для двух участников при счёте 1 200 ₽ можно ввести 500,25 и 699,75. Нажмите «Создать платёж».
4. Подтвердите свою долю и отдельно примите учебное решение за каждого друга в разделе «Симулятор банка». Подтверждение всех долей завершит оплату. Чтобы проверить отказ, создайте другой платёж и нажмите «Отклонить».
5. Для проверки тайм-аута оставьте новый платёж без решения до окончания отсчёта. Страница запрашивает состояние каждые две секунды, пока платёж активен. Решение об истечении срока принимает сервер.

Чтобы вернуться к платежу после закрытия страницы, откройте один из пяти последних заказов на вкладке «Платежи» или сохранённую ссылку `/payments/{payment_id}`. Платежи доступны только создателю.

### Проверка интерфейса

Автоматический браузерный тест использует отдельную тестовую базу, установленный Microsoft Edge и Playwright. Временный сервер запускается на свободном локальном порту. Команды для PowerShell из корня проекта при настроенном `TEST_DATABASE_URL` и локальном HTTP с `COOKIE_SECURE=false` приведены ниже.

```powershell
.\.venv\Scripts\python.exe -m pip install playwright
.\.venv\Scripts\python.exe -m pytest -q tests/browser_payments.py
```

### Создание платежа через API

Для демонстрации войдите в сервис, добавьте двух друзей и откройте [Swagger UI](http://127.0.0.1:8000/docs) в том же браузере.

1. Получите UUID друзей через `GET /api/v1/friends`. Подставьте их в `friend_ids` вместо примеров.
2. Выполните `POST /api/v1/payments/scan` с таким JSON.

```json
{
  "qr_payload": "countmein://pay?merchant=cafe-demo&amount=1200.00&currency=RUB&ref=order-1001",
  "friend_ids": [
    "00000000-0000-0000-0000-000000000002",
    "00000000-0000-0000-0000-000000000003"
  ]
}
```

3. В ответе 201 найдите `id` платежа. Создатель добавляется автоматически. Встроенный BankSimulator создаёт три локальные операции по 400,00 RUB в статусе `pending`. У каждой доли в `participants` есть свой `bank_operation_id`.
4. Проверьте `GET /api/v1/payments/{payment_id}`. Платёж виден только создателю. Повторный scan с теми же данными вернёт 200 и прежние идентификаторы.

Для явных долей используйте новый ref и добавьте поле `shares` с массивом объектов вида `{"participant_id":"UUID","amount":"400.00"}`. Передайте все доли, включая создателя с UUID из `GET /api/v1/auth/me`. Суммы передаются строками. Порядок участников определяет список friend_ids.

- Ключ повтора — создатель и ref (до 512 символов). Изменение продавца, суммы, порядка участников или рассчитанных долей для того же ключа даёт 409.
- Чужой или отсутствующий друг либо платёж даёт 404. Ошибки формата QR и долей дают 422. При сбое создания вся транзакция откатывается.
- Срок задаёт `PAYMENT_TTL_SECONDS` (по умолчанию 900). Изменение настройки влияет только на новые платежи.

## Подтверждение, отказ и тайм-аут

Все три действия выполняются в сессии создателя платежа. Для POST без Origin и без тела добавьте заголовок `X-CSRF: 1`. Каждый успешный запрос возвращает актуальное состояние платежа и долей.

| Метод и путь | Действие |
| --- | --- |
| `POST /api/v1/payments/{payment_id}/confirm` | Подтвердить свою долю без тела запроса |
| `POST /api/v1/payments/{payment_id}/reject` | Отклонить свою долю без тела запроса |
| `POST /api/v1/simulator/bank/{operation_id}/decision` | Имитировать ответ друга с телом `{"decision":"confirm"}` или `{"decision":"reject"}` |

В симулятор передайте `bank_operation_id` из доли друга. Операция самого создателя и операции чужих платежей недоступны через симулятор (404). Переводы полностью учебные.

1. **Успех.** Для `order-1001` подтвердите свою долю и обе операции друзей. После последнего подтверждения сервис проходит через `ready_to_pay`, записывает один перевод продавцу в `merchant_transfers` и возвращает `completed`. Ключ таблицы — идентификатор платежа.
2. **Отказ.** Повторите scan с `ref=order-1002`. Отклоните любую долю. Она получит статус `rejected`, платёж — `failed`. Состояния остальных долей сохраняются. Перевода продавцу нет.
3. **Тайм-аут.** Для короткой проверки задайте `PAYMENT_TTL_SECONDS=10`, создайте платёж с `ref=order-1003` и оставьте хотя бы одну долю без решения. После `expires_at` запросите платёж через GET. Сессия и ожидавшие доли станут `expired`, подтверждённые доли сохранят статус. Верните прежний срок после проверки.

Решение по доле принимается один раз. Повтор, попытка изменить решение и запрос после завершения возвращают 200 с текущим состоянием. Срок проверяется под блокировкой платежа, включая сам момент `expires_at`. При запуске через `app.main:app` фоновая задача проверяет до 100 просроченных платежей при старте и затем каждые пять секунд. Чтение, повтор scan, решение и удаление друга также проверяют срок. После завершения платежа друга можно удалить, если он не участвует в других активных сессиях.

## Демонстрация через curl с cookie

Запустите сервер, затем выполните блок в другом окне PowerShell. Нужен curl 7.76 или новее. Используйте выданный учебный аккаунт. Пример добавляет друга и создаёт платёж на 1 200 ₽. Пароль передаётся через стандартный ввод curl. Временный файл cookie удаляется при выходе из блока.

```powershell
$base = 'http://127.0.0.1:8000/api/v1'
$jar = New-TemporaryFile
$previousEncoding = $OutputEncoding
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
function Invoke-CountMeInPost($path, $body) {
    $result = $body | ConvertTo-Json -Compress -Depth 5 |
        curl.exe -q -fsS -b $jar.FullName -c $jar.FullName -H 'Content-Type: application/json' --data-binary '@-' "$base/$path"
    if ($LASTEXITCODE) { throw "Ошибка POST $path" }
    if ($result) { $result | ConvertFrom-Json }
}
try {
    $account = Get-Credential -Message 'Учётная запись CountMeIn'
    Invoke-CountMeInPost 'auth/login' @{username=$account.UserName; password=$account.GetNetworkCredential().Password} | Out-Null
    $friend = Invoke-CountMeInPost 'friends' @{name='Bob'; payment_details='demo-bank:bob'}
    $ref = [guid]::NewGuid().ToString()
    $payment = Invoke-CountMeInPost 'payments/scan' @{
        qr_payload="countmein://pay?merchant=cafe-demo&amount=1200.00&currency=RUB&ref=$ref"
        friend_ids=@($friend.id)
    }
    $id = $payment.id
    $op = $payment.participants[1].bank_operation_id
    Invoke-CountMeInPost "payments/$id/confirm" @{} | Out-Null
    Invoke-CountMeInPost "simulator/bank/$op/decision" @{decision='confirm'} | Out-Null
    $final = curl.exe -q -fsS -b $jar.FullName "$base/payments/$id" | ConvertFrom-Json
    if ($LASTEXITCODE) { throw 'Ошибка чтения платежа' }
    $final | Format-List id, status, total_amount, currency
    $final.participants | Format-Table name, amount, status
    Invoke-CountMeInPost 'auth/logout' @{}
} finally {
    $OutputEncoding = $previousEncoding
    Remove-Item -LiteralPath $jar.FullName
}
```

Итоговый GET должен показать `completed` и две доли по 600,00 ₽. Для проверки отказа в следующем запуске замените решение друга на `reject`.
