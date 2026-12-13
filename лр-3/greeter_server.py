"""Сервер приветствий Greeter."""

from concurrent import futures

import grpc

import helloworld_pb2
import helloworld_pb2_grpc


class Greeter(helloworld_pb2_grpc.GreeterServicer):
    """Обработчик четырёх унарных методов."""

    def SayHello(self, request, context):
        """Поприветствовать пользователя."""
        return helloworld_pb2.HelloReply(message=f"Hello, {request.name}!")

    def SayHelloAgain(self, request, context):
        """Повторить приветствие."""
        return helloworld_pb2.HelloReply(message=f"Hello again, {request.name}!")

    def SayMyName(self, request, context):
        """Назвать имя собеседника."""
        return helloworld_pb2.MyNameReply(message=f"You're {request.name}.")

    def SayGoodbye(self, request, context):
        """Попрощаться с пользователем."""
        return helloworld_pb2.GoodbyeReply(message=f"Goodbye, {request.name}!")


def serve(port: int = 50054) -> grpc.Server:
    """Запустить Greeter на отдельном от Recommendations порту."""
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))
    helloworld_pb2_grpc.add_GreeterServicer_to_server(Greeter(), server)
    server.add_insecure_port(f"127.0.0.1:{port}")
    server.start()
    return server


if __name__ == "__main__":
    serve().wait_for_termination()
