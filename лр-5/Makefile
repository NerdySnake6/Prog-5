.PHONY: up test down

up:
	tar -cf - code/Dockerfile code/pyproject.toml code/uv.lock code/*.py stand/celery-stand.html | docker build -f code/Dockerfile -t prog5-lab5 -
	docker compose up --no-build --wait

test:
	docker compose exec -T api python -m unittest -v test_api

down:
	docker compose down
