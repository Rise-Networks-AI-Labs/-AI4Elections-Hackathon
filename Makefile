# Verity tasks. Uses .venv/bin/python when the venv exists.
PYTHON ?= $(shell [ -x .venv/bin/python ] && echo .venv/bin/python || echo python)
CARDS ?= data/cards/cards.json
PORT ?= 8000

.PHONY: install export export-dev threshold threshold-dev audio run run-dev test

install:
	python -m venv .venv
	.venv/bin/pip install -r requirements.txt

export:
	$(PYTHON) scripts/export_cards.py --in data/cards/cards.csv --out data/cards/cards.json

export-dev:
	$(PYTHON) scripts/export_cards.py --in data/cards/dev_cards.csv --out data/cards/dev_cards.json --include-drafts

threshold:
	$(PYTHON) scripts/choose_threshold.py --cards $(CARDS) --offtopic tests/dev_offtopic.csv --variants data/spelling_variants.csv

threshold-dev: export-dev
	$(PYTHON) scripts/choose_threshold.py --cards data/cards/dev_cards.json --offtopic tests/dev_offtopic.csv --variants data/spelling_variants.csv --include-drafts

audio:
	$(PYTHON) scripts/make_card_audio.py --cards $(CARDS) --out audio

run:
	$(PYTHON) -m uvicorn engine.api:create_app --factory --reload --port $(PORT)

run-dev: export-dev
	CARDS_PATH=data/cards/dev_cards.json INCLUDE_DRAFTS=true THRESHOLD=$${THRESHOLD:-0.36} LANG_MIN=$${LANG_MIN:-0.6} \
		$(PYTHON) -m uvicorn engine.api:create_app --factory --reload --port $(PORT)

test:
	$(PYTHON) -m pytest
