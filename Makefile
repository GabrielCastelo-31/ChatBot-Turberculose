VENV = .venv
PYTHON = $(VENV)/bin/python
PIP = $(VENV)/bin/pip
.PHONY: setup-dev install env dev build clean #setup-prod

# Creates the venv ONLY if $(VENV)/bin/python does not exist
$(PYTHON):
	python3 -m venv $(VENV)

# Depends on $(PYTHON), so venv is created automatically first
install: $(PYTHON)
	$(PIP) install -r backend/requirements.txt
	cd frontend && npm install

env:
	./setup-env.sh

dev: env install
	docker compose up --wait -d

build: env install
	docker compose up --build -d
clean:
	rm -rf $(VENV)

