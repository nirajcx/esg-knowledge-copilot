.PHONY: setup setup-all backend verify-db

setup:
	uv run --locked python -m scripts.init_env
	docker compose up -d --wait db
	uv run --locked alembic upgrade head
	uv run --locked python -m scripts.seed_demo

setup-all: setup
	npm --prefix frontend ci

backend: setup
	uv run --locked python -m scripts.serve

verify-db: setup
	ESG_TEST_POSTGRES=1 uv run --locked pytest -q

.PHONY: rag
rag: setup
	ESG_ENABLE_EMBEDDINGS=true ESG_ENABLE_INFERENCE=true uv run --offline --locked --group inference python -m scripts.serve
