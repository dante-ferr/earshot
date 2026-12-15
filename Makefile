REPO    ?=
TRIGGER ?=
WHISPER ?= large-v3
ARGS    ?=

EARSHOT = uv run python -m earshot $(if $(REPO),"$(REPO)") --whisper "$(WHISPER)" $(ARGS)

.PHONY: run test eval transcribe repo trigger setup help

run: ## Listen and answer (default)
	$(EARSHOT)

test: ## Run the tests
	uv run python -m unittest discover -v -t . -s tests

eval: ## Stress test with synthetic voices and Claude Haiku (slow, spends usage)
	uv run --with espeakng-loader python -m evals dialogues
	uv run --with espeakng-loader python -m evals voices

transcribe: ## Only transcribe and detect, without calling Claude
	$(EARSHOT) --no-answer

repo: ## Change the saved repository (asks, or takes REPO=path)
	uv run python -m earshot --set-repo "$(REPO)"

trigger: ## Change the saved trigger (asks, or takes TRIGGER="text")
	uv run python -m earshot --set-trigger "$(TRIGGER)"

setup: ## Install the libraries and download the speech models
	uv sync
	uv run python -c 'from faster_whisper.utils import download_model; download_model("$(WHISPER)")'

help: ## List the targets
	@grep -E '^[a-z]+:.*##' $(MAKEFILE_LIST) | sed 's/:.*## /\t/'
	@echo 'Variables: REPO=path TRIGGER="text" WHISPER=$(WHISPER) ARGS="--trigger Ana"'
