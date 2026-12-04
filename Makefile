VENV = .venv
PYTHON = $(VENV)/bin/python
PIP = $(VENV)/bin/pip
.PHONY: setup-dev install env dev seed-dev build clean #setup-prod

# Creates the venv ONLY if $(VENV)/bin/python does not exist
$(PYTHON):
	python3 -m venv $(VENV)

# Depends on $(PYTHON), so venv is created automatically first
install: $(PYTHON)
	$(PIP) install -r backend/requirements.txt
	cd frontend && npm install

env:
	./setup-env.sh

seed-dev:
	./scripts/seed-dev-accounts.sh

dev: env install
	docker compose up --wait -d
	./scripts/seed-dev-accounts.sh

build: env install
	docker compose up --build --wait -d
	./scripts/seed-dev-accounts.sh
clean:
	rm -rf $(VENV)

