REPO    ?=
TRIGGER ?=
WHISPER ?= large-v3
MODEL   ?=
AGENT   ?=
ARGS    ?=

EARSHOT = uv run python -m earshot $(if $(REPO),"$(REPO)") --whisper "$(WHISPER)" $(if $(AGENT),--agent "$(AGENT)") $(if $(MODEL),--model "$(MODEL)") $(ARGS)

.PHONY: run gui test eval transcribe repo trigger model links setup help

run: ## Listen and answer (default)
	$(EARSHOT)

gui: ## Open the window (runs the command line underneath)
	uv run --extra gui python -m earshot.gui $(ARGS)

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

model: ## Change the saved model (pick from a list, or MODEL=name)
	uv run python -m earshot --set-model "$(MODEL)" $(if $(AGENT),--agent "$(AGENT)")

links: ## Make clicking a line in the terminal ask the agent (earshot:// links)
	uv run python -m earshot.output.links --install

setup: ## Install the libraries, the speech model and the terminal links
	uv sync --extra gui
	uv run python -m earshot.output.links --install
	uv run python -c 'from faster_whisper.utils import download_model; download_model("$(WHISPER)")'

help: ## List the targets
	@grep -E '^[a-z]+:.*##' $(MAKEFILE_LIST) | sed 's/:.*## /\t/'
	@echo 'Variables: REPO=path TRIGGER="text" WHISPER=$(WHISPER) AGENT=claude|grok|gemini|composer MODEL=sonnet ARGS="--trigger Ana"'
