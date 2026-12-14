REPO    ?= ../zanux-sosim
WHISPER ?= large-v3-turbo
ARGS    ?=

EARSHOT = uv run earshot.py "$(REPO)" --whisper "$(WHISPER)" $(ARGS)

.PHONY: run transcribe setup help

run: ## Listen and answer (default)
	$(EARSHOT)

transcribe: ## Only transcribe and detect, without calling Claude
	$(EARSHOT) --no-answer

setup: ## Install the libraries and download the Whisper model
	uv sync
	uv run python -c 'from faster_whisper.utils import download_model; download_model("$(WHISPER)")'

help: ## List the targets
	@grep -E '^[a-z]+:.*##' $(MAKEFILE_LIST) | sed 's/:.*## /\t/'
	@echo 'Variables: REPO=$(REPO) WHISPER=$(WHISPER) ARGS="--name Ana"'
