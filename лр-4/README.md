# ЛР-4. Сервис сокращения ссылок на FastAPI и Redis

Автор — Игорь Калинин. Работа выполнена по [инструкции преподавателя](https://gist.github.com/nzhukov/d3ad560182a0719f07a89375a212670a) и [вебинару Яндекс Практикума](https://www.youtube.com/watch?v=VevV9Mr9oEA). Вебинар длится 1:56:20. В работе использованы показанные в нём идеи создания и проверки коротких ссылок, обработки коллизий, разделения слоя хранения и подключения к Redis. Шаги по `uv`, Compose и тестам взяты из инструкции.

Сервис принимает абсолютный адрес HTTP или HTTPS, сохраняет его в Redis и выдаёт короткую ссылку. Переход по ней возвращает временное перенаправление на исходный адрес. Данные остаются в Redis после перезапуска приложения.

![Три маршрута в Swagger UI](swagger.png)

## Структура

- При создании проекта выполнено `uv init --bare --name url-shortener-lab4 --python 3.11`. Параметр `--name` нужен, потому что каталог `лр-4` не подходит для имени Python-пакета. В уже клонированном репозитории повторять `uv init` и `git init` не нужно.
- `url_shortener/app.py` содержит модели и три HTTP-маршрута.
- `url_shortener/repository.py` формирует коды и разрешает коллизии.
- `url_shortener/redis_client.py` выполняет асинхронные операции `GET` и атомарный `SET NX`.
- `tests/test_links.py` содержит проверки API с отдельным тестовым Redis.
- `pyproject.toml` и `uv.lock` фиксируют зависимости. Dockerfile и `compose.yaml` разворачивают приложение и Redis.

Код состоит из первых шести шестнадцатеричных символов SHA-256 адреса в UTF-8. При занятом коде сервис сравнивает сохранённый URL с новым. Повторный запрос получает существующий код. Для другого URL проверяются варианты с суффиксами `-1`, `-2` и далее. После 100 безуспешных попыток возвращается HTTP 503. Redis-ключ имеет вид `link:{code}`.

## Быстрый запуск в Docker Compose

Нужны Docker и Compose. Из корня репозитория выполните команды

```bash
cd лр-4
docker compose up --build -d
docker compose ps
```

Приложение доступно на [http://localhost:8080/docs](http://localhost:8080/docs). Compose публикует порт 8080 только на `127.0.0.1`. Redis доступен приложению по имени `redis` во внутренней сети и хранит данные в томе `redis_data`. Compose ждёт успешного `redis-cli ping`, прежде чем запускать приложение.

После работы остановите стенд командой `docker compose down`. Она сохраняет том с данными. Если нужно начать заново с пустым хранилищем, удалите том отдельно.

## Локальный запуск через uv

Использованы Python 3.11.15 и uv 0.11.7. В папке `лр-4` выполните

```bash
uv sync --locked
uv run --locked python --version
docker run --rm -d --name shortener-redis -p 127.0.0.1:6379:6379 redis:7-alpine
docker exec shortener-redis redis-cli PING
uv run --locked uvicorn url_shortener.app:app --reload --port 8080
```

Перед локальным запуском остановите приложение Compose, если оно занимает порт 8080. После проверки остановите сервер через Ctrl+C и Redis командой `docker stop shortener-redis`.

Приложение читает две переменные окружения. `REDIS_URL` по умолчанию равен `redis://localhost:6379/0`. `BASE_URL` по умолчанию равен `http://localhost:8080` и используется в поле `short_url`. В Compose эти значения задаются в `compose.yaml`, а Redis доступен по адресу `redis://redis:6379/0`. Один асинхронный Redis-клиент создаётся на время работы приложения и закрывается при его остановке. Ответы Redis декодируются в строки.

## API и воспроизведение проверки

Создайте короткую ссылку

```bash
curl -i -X POST http://localhost:8080/links \
  -H 'Content-Type: application/json' \
  -d '{"url":"https://example.org/"}'
```

Полученный ответ

```http
HTTP/1.1 201 Created
content-type: application/json

{"code":"8198d1","short_url":"http://localhost:8080/8198d1"}
```

Код детерминированный. Поиск и переход проверяются командами

```bash
curl -i http://localhost:8080/links/8198d1
curl -i http://localhost:8080/8198d1
docker compose exec redis redis-cli GET link:8198d1
```

Они вернули соответственно `200` с `{"code":"8198d1","url":"https://example.org/"}`, `307` с заголовком `Location: https://example.org/` и строку `https://example.org/` из Redis. Повторный `POST` с тем же адресом вернул `8198d1`.

После `docker compose restart app` переход по `http://localhost:8080/8198d1` снова вернул `307`. При проверке сразу после рестарта приложение ещё запускалось, поэтому для автоматических запросов полезен `curl --retry 5 --retry-all-errors --retry-delay 1`. Redis и его том при рестарте приложения сохраняются.

Некорректный `{"url":"example"}` вернул `422`. Запросы `GET /missing` и `GET /links/missing` вернули `404`. Маршруты `/docs` и `/openapi.json` доступны.

### Проверка коллизии

Из папки `лр-4` при запущенном Compose выполните

```bash
docker compose exec redis redis-cli SET link:4c2ca2 https://occupied.example/
curl -i -X POST http://localhost:8080/links \
  -H 'Content-Type: application/json' \
  -d '{"url":"https://collision.example/path"}'
docker compose exec redis redis-cli GET link:4c2ca2
docker compose exec redis redis-cli GET link:4c2ca2-1
```

Первые шесть символов SHA-256 тестового URL равны `4c2ca2`. В проверке сервис вернул `201` и код `4c2ca2-1`. Старая запись осталась `https://occupied.example/`, новая записалась как `https://collision.example/path`. Повторный запрос этого URL выдаёт тот же код с суффиксом.

## Тесты

Тесты используют второй контейнер Redis на порту 6380. Каждый тест очищает только базу 15 в этом контейнере. Он не затрагивает данные Compose.

```bash
cd лр-4
docker run --rm -d --name shortener-test-redis -p 127.0.0.1:6380:6379 redis:7-alpine
docker exec shortener-test-redis redis-cli PING
uv run --locked pytest -q
docker stop shortener-test-redis
```

Результат локального запуска — `10 passed`. Проверены создание и поиск, `307`, валидация `422`, два варианта `404`, повторная отправка, коллизия, повтор после коллизии и исчерпание лимита с ответом `503`. Появилось одно предупреждение из `fastapi.testclient` о совместимости его текущей версии с `httpx`. Все тесты прошли.

## Итог

Сервис работает с одним Redis и сохраняет прежнее соответствие при коллизии кодов. Выбор экземпляра Redis, упомянутый в названии вебинара, в этой лабораторной не требуется. По инструкции это задача следующей работы. Логика хранения находится в отдельном слое, поэтому HTTP-маршруты можно сохранить при дальнейшем расширении.
