# ЛР-3. Protocol Buffers и gRPC на практике

Локальная реализация [задания из Colab](https://drive.google.com/file/d/1Jm3R78LdC6KRbwZVnBy9fzYP8_r6RchC/view).
Пользователь выбирает категорию книг. Marketplace принимает HTTP-запрос,
запрашивает подборку по gRPC и показывает её на странице или возвращает JSON.
Recommendations выбирает книги случайно из каталога в памяти. В этой учебной
версии `user_id` передаётся в запросе, история чтения не хранится.

```text
Браузер или curl  ── HTTP ──▶  Marketplace  ── gRPC / Protobuf ──▶  Recommendations
                               FastAPI                              каталог из 11 книг
                               127.0.0.1:8001                       порт 50051
```

![Главная страница Marketplace с тремя книгами в категории «Фантастика»](marketplace.png)

## Быстрый запуск в Docker Compose

Нужен запущенный Docker с Compose. Из корня репозитория выполните команды

```bash
cd лр-3/microservices
docker compose up --build -d
docker compose ps
```

Откройте [главную страницу](http://127.0.0.1:8001/),
[фантастику](http://127.0.0.1:8001/?category=science_fiction)
или [Swagger UI](http://127.0.0.1:8001/docs). При первом запуске дождитесь
готовности обоих сервисов. Порт 8000 на компьютере был занят, поэтому Compose
перенаправляет запросы с порта 8001 на порт 8000 контейнера.

При сборке каждый Dockerfile устанавливает зависимости и генерирует Python-код
из [общего контракта](microservices/protos/recommendations.proto).
Marketplace обращается к `recommendations:50051` по имени сервиса в сети Compose.
Порт gRPC на компьютере не публикуется.

Состояние после запуска по данным `docker compose ps`

| Контейнер | Состояние | Порты |
| --- | --- | --- |
| `prog5-lab3-marketplace-1` | Up | `127.0.0.1:8001->8000/tcp` |
| `prog5-lab3-recommendations-1` | Up | `50051/tcp` |

Проверка из той же папки

```bash
docker compose exec recommendations python -m pytest -q
docker compose exec marketplace python -m pytest -q
docker compose logs --tail 10 marketplace
```

Остановка и удаление контейнеров лабораторной

```bash
docker compose down
```

## Запуск в Python без Docker

Проверено на macOS с Python 3.12.13 и Make. Сначала остановите контейнеры
лабораторной, если они уже используют порт 8001. Для работы без Jupyter
ячейки `%%writefile` сохранены в файлы, установка пакетов перенесена
в `requirements.txt`, а команды генерации кода собраны в [Makefile](Makefile).

В первом терминале из корня репозитория подготовьте окружение и запустите
примеры из частей 1–5. Команда `make demo` вызывает `make generate` и
последовательно запускает два скрипта. Учебные серверы используют локальные
порты 50052–50054 и завершаются автоматически.

```bash
cd лр-3
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
make demo
make recommendations
```

Оставьте Recommendations запущенным. Во втором терминале из корня репозитория
запустите Marketplace

```bash
cd лр-3
source .venv/bin/activate
make marketplace
```

В третьем терминале из корня репозитория выполните тесты

```bash
cd лр-3
source .venv/bin/activate
make test
```

Адрес сайта тот же, что в Compose. Для остановки нажмите Ctrl+C в каждом
терминале с сервером. При изменении схем выполните `make generate` и
перезапустите процессы. Файлы `*_pb2.py`, `*_pb2.pyi` и `*_pb2_grpc.py`
создаются компилятором и не хранятся в Git.

## Результаты работы

### 1. Сериализация книги

[protobuf_demo.py](protobuf_demo.py) создаёт книгу *Solaris* по
[схеме библиотеки](protos/library/v1/library.proto), записывает её в байты
и восстанавливает через `Book.FromString`. Восстановленная книга равна исходной.
У автора поле `optional birth_year` отличает отсутствие значения от нуля.
В группе `oneof source` запись `ebook_url` очищает прежнее значение `isbn`.

| Измерение | Protobuf | JSON |
| --- | ---: | ---: |
| Одна книга, байт | 100 | 243 |
| Каталог из 1 000 книг, байт | 49 566 | 152 597 |
| Сериализация каталога, мс | 0,046 | 0,620 |
| Чтение каталога, мс | 0,061 | 0,539 |

Время усреднено по 200 повторам одного локального запуска. Для JSON использован
готовый словарь и стандартный модуль `json`. На этих данных каталог в Protobuf
занял примерно в 3,1 раза меньше места.

### 2. Разбор байтов и изменение схемы

У `Demo(a=300)` три байта — `08 ac 02`. Ключ поля с номером 1 и типом
VARINT равен `(1 << 3) | 0 = 8`. Число 300 раскладывается как
`44 + 2 × 128`. К младшей группе `0x2c` добавляется бит продолжения
`0x80`, получается `0xac`. Последняя группа равна `0x02`.
Скрипт сверяет эти байты с результатом сериализации.

Для −1 поле `int32` вместе с ключом заняло 11 байт, а `sint32` с ZigZag —
2 байта. Упакованный список `[1, 2, 300]` дал `2a 04 01 02 ac 02`.

При пересылке сообщения из [v2](protos/evolution/v2/user.proto) через
[v1](protos/evolution/v1/user.proto) новое поле `email` сохранилось.
Номер 3 и имя удалённого поля `nickname` зарезервированы.
В отдельном опыте замена типа `name` со строки на число дала 0 вместо
`Eve` без ошибки разбора. Поэтому менять смысл занятого номера поля опасно.

### 3–5. Вызовы gRPC

[grpc_demo.py](grpc_demo.py) выполняет запросы к трём локальным серверам.

| Сервер | Что проверено | Результат |
| --- | --- | --- |
| [Greeter](greeter_server.py) | Два приветствия, затем добавление `SayMyName` и `SayGoodbye` | Клиент получил `You're Heisenberg.` и `Goodbye, World!` |
| [Stats](stats_server.py) | Серверный поток `Countdown` | Значения от 5 до 0. При отмене другого потока получен `CANCELLED` |
| Stats | Клиентский поток `Sum` | Сумма 1, 2, 3,5 и 10 равна 16,5 |
| Stats | Двунаправленный `RunningAverage` | Для 10, 20, 30, 40 получены средние 10, 15, 20, 25 |
| [LibraryService](library_server.py) | Поиск книги и метаданные | `Solaris`, `x-request-id=req-42`, `x-served-by=library-1` |
| LibraryService | Запросы книг 999 и 0 | `NOT_FOUND` и `INVALID_ARGUMENT` |
| LibraryService | `BuildReport` без токена и с дедлайном 0,5 с при работе 2 с | `UNAUTHENTICATED` и `DEADLINE_EXCEEDED` |
| LibraryService | `AddBooks` с книгами *Dune* и *Cosmos* | В каталоге стало 6 книг вместо 4 |
| LibraryService | Параллельные запросы через `grpc.aio` | Получены книги 1–6, для 42 вернулся `NOT_FOUND` |

В примере с неправильным типом клиент передал `MyNameReply` вместо
`MyNameRequest`. Вызов прошёл, потому что оба сообщения содержат строку
под номером 1. Для `BuildReport` используется учебный токен, его можно
задать переменной `LIBRARY_TOKEN`. Сервер поддерживает reflection.

### 6. Проверка микросервисов

[Marketplace](microservices/marketplace/marketplace.py) принимает обязательный
`user_id`, категорию `mystery`, `science_fiction` или `self_help` и лимит
`max_results` от 1 до 10. По умолчанию выдаёт до трёх детективов.
[Recommendations](microservices/recommendations/recommendations.py)
исключает прочитанные книги перед случайным выбором.

Запрос двух книг из категории фантастики без книг 5 и 6

```bash
curl -i 'http://127.0.0.1:8001/api/v1/recommendations?user_id=1&category=science_fiction&max_results=2&exclude_ids=5&exclude_ids=6'
```

Ответ при запуске в Compose, порядок книг может меняться

```http
HTTP/1.1 200 OK
content-type: application/json

[{"id":8,"title":"Solaris"},{"id":7,"title":"Dune"}]
```

Для проверки совместимости исходный Marketplace из Colab запущен отдельно
на порту 18001 с кодом, сгенерированным по старой схеме без `exclude_ids`.
Запрос с `user_id=1` к новому серверу вернул HTTP 200 и книги 3, 2, 4.
Отсутствующее поле `repeated int32 exclude_ids = 4` читается как пустой список.

| Проверка | Результат |
| --- | --- |
| `max_results=50` | FastAPI вернул 422 до обращения к gRPC |
| Пустая категория на стороне gRPC | Интеграционный тест подменил соответствие категории и получил HTTP 400 для `INVALID_ARGUMENT` |
| Остановка Recommendations | Marketplace вернул HTTP 503 и остался запущен |
| Повторный запуск Recommendations | Marketplace снова вернул книги без перезапуска |

Отказ можно воспроизвести из `лр-3/microservices` при запущенном Compose

```bash
docker compose stop recommendations
curl -i 'http://127.0.0.1:8001/api/v1/recommendations?user_id=1'
docker compose start recommendations
curl --retry 5 --retry-delay 1 -i 'http://127.0.0.1:8001/api/v1/recommendations?user_id=1'
```

Ответ при остановленном Recommendations

```http
HTTP/1.1 503 Service Unavailable
content-type: application/json

{"detail":"Recommendations service is unavailable"}
```

### Итог тестирования

| Набор | На macOS | В Compose |
| --- | ---: | ---: |
| [Тесты Recommendations](microservices/recommendations/test_recommendations.py) | 7 passed | 7 passed |
| [Тесты Marketplace](microservices/marketplace/test_marketplace_integration.py) | 7 passed | 7 passed |

<details>
<summary>Дополнительная проверка с ручным запуском контейнеров</summary>

Из папки `лр-3/microservices` при свободном порте 8001 выполнены команды

```bash
docker build -f recommendations/Dockerfile -t prog5-lab3-recommendations .
docker build -f marketplace/Dockerfile -t prog5-lab3-marketplace .
docker network create prog5-lab3-manual
docker run -d --rm --network prog5-lab3-manual --name prog5-lab3-rec prog5-lab3-recommendations
docker run -d --rm --network prog5-lab3-manual --name prog5-lab3-web \
  -e RECOMMENDATIONS_HOST=prog5-lab3-rec -p 127.0.0.1:8001:8000 prog5-lab3-marketplace
curl --retry 6 --retry-all-errors --retry-delay 1 'http://127.0.0.1:8001/api/v1/recommendations?user_id=1'
docker stop prog5-lab3-web prog5-lab3-rec
docker network rm prog5-lab3-manual
```

Оба контейнера находились в общей сети. После старта Marketplace вернул три
детектива с идентификаторами 1, 3 и 4.

</details>
