"""Локальные клиенты для Greeter, Stats и LibraryService из частей 3–5."""

import asyncio
import time
from contextlib import contextmanager

import grpc

import greeter_server
import helloworld_pb2
import helloworld_pb2_grpc
import library_server
import stats_pb2
import stats_pb2_grpc
import stats_server
from library.v1 import library_pb2, library_service_pb2, library_service_pb2_grpc


@contextmanager
def local_channel(server: grpc.Server, port: int):
    """Открыть канал и остановить учебный сервер при выходе."""
    try:
        with grpc.insecure_channel(f"127.0.0.1:{port}") as channel:
            grpc.channel_ready_future(channel).result(timeout=5)
            yield channel
    finally:
        server.stop(grace=None).wait()


def greet(channel: grpc.Channel) -> None:
    """Вызвать четыре метода и показать совместимость полей разных сообщений."""
    stub = helloworld_pb2_grpc.GreeterStub(channel)
    request = helloworld_pb2.HelloRequest(name="World")
    print(stub.SayHello(request, timeout=5).message)
    print(stub.SayHelloAgain(request, timeout=5).message)
    name = helloworld_pb2.MyNameRequest(name="Heisenberg")
    print(stub.SayMyName(name, timeout=5).message)
    wrong = helloworld_pb2.MyNameReply(message="Heisenberg")
    print("Ответ вместо запроса:", stub.SayMyName(wrong, timeout=5).message)
    goodbye = helloworld_pb2.GoodbyeRequest(name="World")
    print(stub.SayGoodbye(goodbye, timeout=5).message)


def numbers(values, delay=0):
    """Передать числа последовательно с необязательной паузой."""
    for value in values:
        yield stats_pb2.Number(value=value)
        if delay:
            time.sleep(delay)


def stream_stats(channel: grpc.Channel) -> None:
    """Проверить три вида потоков, отмену и ошибку ввода."""
    stats_stub = stats_pb2_grpc.StatsStub(channel)
    # Серверный поток: ответы приходят по мере готовности
    start = time.monotonic()
    for reply in stats_stub.Countdown(stats_pb2.CountdownRequest(start=5), timeout=10):
        print(f"{time.monotonic() - start:4.1f} с: {reply.value}")

    summary = stats_stub.Sum(numbers([1, 2, 3.5, 10]), timeout=5)
    print(f"Сумма {summary.total} из {summary.count} чисел")

    for reply in stats_stub.RunningAverage(
        numbers([10, 20, 30, 40], delay=0.3), timeout=10
    ):
        print(f"  ← среднее после {reply.count} чисел: {reply.average}")

    # Отмена потока клиентом и ошибка INVALID_ARGUMENT
    responses = stats_stub.Countdown(stats_pb2.CountdownRequest(start=20), timeout=10)
    try:
        for reply in responses:
            print(reply.value, end=" ")
            if reply.value == 17:
                responses.cancel()  # больше не нужно
    except grpc.RpcError as error:
        print("\nВызов завершён:", error.code())

    try:
        list(stats_stub.Countdown(stats_pb2.CountdownRequest(start=-1), timeout=5))
    except grpc.RpcError as error:
        print("Ошибка:", error.code(), "—", error.details())


def visit_library(channel: grpc.Channel) -> None:
    """Проверить метаданные, ошибки, дедлайны и загрузку книг."""
    library_stub = library_service_pb2_grpc.LibraryServiceStub(channel)
    book, call = library_stub.GetBook.with_call(
        library_service_pb2.GetBookRequest(id=1),
        metadata=[("x-request-id", "req-42")],
        timeout=2,
    )
    print(book.title, "—", book.authors[0].name)
    print("Метаданные ответа:", dict(call.trailing_metadata()))

    for book_id in (2, 999, 0):
        try:
            found = library_stub.GetBook(
                library_service_pb2.GetBookRequest(id=book_id), timeout=2
            )
            print(f"id={book_id}: {found.title}")
        except grpc.RpcError as error:
            print(f"id={book_id}: {error.code().name} — {error.details()}")

    # Серверный поток с фильтром
    for found in library_stub.ListBooks(
        library_service_pb2.ListBooksRequest(genre=library_pb2.GENRE_FICTION), timeout=5
    ):
        print(found.id, found.title)

    auth = [("authorization", f"Bearer {library_server.API_TOKEN}")]
    scenarios = [
        ("без токена", [], 1.0, 5),
        ("короткий дедлайн", auth, 2.0, 0.5),
        ("успех", auth, 1.0, 5),
    ]
    for title, metadata, work_seconds, timeout in scenarios:
        started = time.monotonic()
        try:
            report = library_stub.BuildReport(
                library_service_pb2.BuildReportRequest(work_seconds=work_seconds),
                metadata=metadata,
                timeout=timeout,
            )
            result = f"OK: {report.total_books} книги, {dict(report.books_by_genre)}"
        except grpc.RpcError as error:
            result = f"{error.code().name} — {error.details()}"
        print(f"{title:<18} {time.monotonic() - started:4.1f} с  {result}")
    books = [
        library_pb2.Book(id=5, title="Dune", genre=library_pb2.GENRE_FICTION),
        library_pb2.Book(id=6, title="Cosmos", genre=library_pb2.GENRE_SCIENCE),
    ]
    report = library_stub.AddBooks(iter(books), timeout=2)
    print("После AddBooks:", report.total_books, dict(report.books_by_genre))
    assert report.total_books == 6
    assert (
        library_stub.GetBook(library_service_pb2.GetBookRequest(id=5), timeout=2).title
        == "Dune"
    )


async def fetch_many(ids: list[int]) -> None:
    """Получить несколько книг параллельно, сохраняя порядок результатов."""
    async with grpc.aio.insecure_channel("127.0.0.1:50052") as channel:
        stub = library_service_pb2_grpc.LibraryServiceStub(channel)
        calls = [
            stub.GetBook(library_service_pb2.GetBookRequest(id=i), timeout=2)
            for i in ids
        ]
        results = await asyncio.gather(*calls, return_exceptions=True)
    for book_id, result in zip(ids, results):
        if isinstance(result, grpc.aio.AioRpcError):
            print(f"id={book_id}: {result.code().name}")
        else:
            print(f"id={book_id}: {result.title}")


if __name__ == "__main__":
    with local_channel(greeter_server.serve(), 50054) as connection:
        greet(connection)
    with local_channel(stats_server.serve(), 50053) as connection:
        stream_stats(connection)
    with local_channel(library_server.serve(), 50052) as connection:
        visit_library(connection)
        asyncio.run(fetch_many([1, 2, 3, 4, 5, 6, 42]))
