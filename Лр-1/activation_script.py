"""Подключить удалённый импорт модулей и пакетов через requests."""

import sys
from importlib.util import spec_from_loader

import requests


class URLImporter:
    """Найти и загрузить Python-код по HTTP."""

    def __init__(self, base_url):
        """Запомнить адрес удалённого каталога."""
        self.base_url = base_url.rstrip("/")
        self.sources = {}

    def find_spec(self, fullname, target=None):
        """Найти пакет или обычный модуль на сервере."""
        name = fullname.rsplit(".", 1)[-1]
        variants = ((f"{name}/__init__.py", True), (f"{name}.py", False))

        for filename, is_package in variants:
            url = f"{self.base_url}/{filename}"
            try:
                response = requests.get(url, timeout=5)
                if response.status_code == 404:
                    continue
                response.raise_for_status()
            except requests.RequestException as error:
                print(f"Сервер недоступен: {self.base_url}", file=sys.stderr)
                raise ImportError(url) from error

            self.sources[fullname] = response.content
            spec = spec_from_loader(
                fullname, self, origin=url, is_package=is_package
            )
            if is_package:
                spec.submodule_search_locations = [f"{self.base_url}/{name}"]
            return spec

        return None

    def create_module(self, spec):
        """Поручить создание модуля Python."""
        return None

    def exec_module(self, module):
        """Выполнить скачанный код внутри модуля."""
        module.__file__ = module.__spec__.origin
        source = self.sources.pop(module.__name__)
        exec(compile(source, module.__file__, "exec"), module.__dict__)


def url_hook(path):
    """Обработать HTTP-адрес из sys.path."""
    if not isinstance(path, str) or not path.startswith(("http://", "https://")):
        raise ImportError
    return URLImporter(path)


sys.path_hooks.append(url_hook)
sys.path_importer_cache.clear()
