VENV = .venv
PYTHON = $(VENV)/bin/python
PIP = $(VENV)/bin/pip
.PHONY: setup-dev install env seed-dev seed-cmed build clean #setup-prod

# Creates the venv ONLY if $(VENV)/bin/python does not exist
$(PYTHON):
	python3 -m venv $(VENV)

# Depends on $(PYTHON), so venv is created automatically first
install: $(PYTHON)
	$(PIP) install -r backend/requirements.txt
	cd frontend && npm install

env:
	./setup-env.sh

seed-cmed:
	@if [ -f materiais_extras/TA_PRECO_MEDICAMENTO.csv ]; then \
		docker compose cp materiais_extras/TA_PRECO_MEDICAMENTO.csv backend:/tmp/TA_PRECO_MEDICAMENTO.csv && \
		docker compose exec -T backend python -m backend.cli.import_cmed /tmp/TA_PRECO_MEDICAMENTO.csv && \
		docker compose exec -T backend rm -f /tmp/TA_PRECO_MEDICAMENTO.csv; \
	else \
		echo "CSV CMED não encontrado em materiais_extras/TA_PRECO_MEDICAMENTO.csv (usando apenas base curada no PostgreSQL)."; \
	fi

seed-dev:
	./scripts/seed-dev-accounts.sh
	$(MAKE) seed-cmed

dev: env install
	docker compose up --wait -d
	$(MAKE) seed-dev

build: env install
	docker compose up --build --wait -d
	$(MAKE) seed-dev
clean:
	rm -rf $(VENV)

