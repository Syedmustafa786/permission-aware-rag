PYTHON ?= python3

.PHONY: install test demo eval serve

install:  ## Install dependencies (offline mode needs only these)
	$(PYTHON) -m pip install -r requirements-dev.txt

test:  ## Unit tests (offline)
	$(PYTHON) -m pytest

demo:  ## Scripted walkthrough with the offline mock generator
	$(PYTHON) -m permission_rag.demo

eval:  ## Golden-set evaluation (81 cases); exit 1 on any leak or unexpected failure
	$(PYTHON) eval.py

serve:  ## Run the API on http://localhost:8000
	$(PYTHON) -m uvicorn permission_rag.api:app --port 8000
