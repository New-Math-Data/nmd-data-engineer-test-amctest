.PHONY: help init check clean build-lambda-artifacts deploy-dev

.DEFAULT_GOAL := help

UV := uv

# Colors
BLUE := \033[36m
GREEN := \033[32m
YELLOW := \033[33m
RED := \033[31m
RESET := \033[0m

##@ General
help: ## Show this help
	@awk 'BEGIN {FS = ":.*##"; printf "\n$(BLUE)Usage:$(RESET)\n  make $(GREEN)<target>$(RESET)\n"} /^[a-zA-Z_0-9-]+:.*?##/ { printf "  $(GREEN)%-15s$(RESET) %s\n", $$1, $$2 } /^##@/ { printf "\n$(YELLOW)%s$(RESET)\n", substr($$0, 5) }' $(MAKEFILE_LIST)

##@ Setup
init: ## Initialize project on new machine (installs uv if needed)
	@command -v uv >/dev/null 2>&1 || { echo "$(BLUE)Installing uv...$(RESET)"; curl -LsSf https://astral.sh/uv/install.sh | sh; }
	@command -v prek >/dev/null 2>&1 || { echo "$(BLUE)Installing prek...$(RESET)"; curl --proto '=https' --tlsv1.2 -LsSf https://github.com/j178/prek/releases/download/v0.3.0/prek-installer.sh | sh; }
	@TF_REQUIRED=$$(grep -oE 'required_version\s*=\s*"[^"]*"' terraform/live/dev/main.tf | grep -oE '[0-9]+\.[0-9]+\.[0-9]+'); \
	if command -v terraform >/dev/null 2>&1; then \
		TF_CURRENT=$$(terraform version -json 2>/dev/null | grep -o '"terraform_version": "[^"]*"' | cut -d'"' -f4 || terraform version | head -1 | grep -oE '[0-9]+\.[0-9]+\.[0-9]+'); \
		if printf '%s\n%s\n' "$$TF_REQUIRED" "$$TF_CURRENT" | sort -V | head -1 | grep -q "$$TF_REQUIRED"; then \
			echo "$(GREEN)✓ Terraform $$TF_CURRENT (>= $$TF_REQUIRED required)$(RESET)"; \
		else \
			echo "$(RED) **************************************************$(RESET)"; \
			echo "$(RED)✗ Terraform $$TF_CURRENT is outdated (>= $$TF_REQUIRED required)$(RESET)"; \
			echo "$(RED)  Upgrade your version of Terraform$(RESET)"; \
			echo "$(RED) **************************************************$(RESET)"; \
		fi; \
	else \
		echo "$(RED)✗ Terraform not found (>= $$TF_REQUIRED required)$(RESET)"; \
		echo "$(YELLOW) Install terraform on your machine $(RESET)"; \
	fi
	@echo "$(YELLOW)✓  Running uv sync to create or update python virtual env$(RESET)"
	$(UV) sync --all-groups
	@echo "$(GREEN)✓  Python virtual environment is ready$(RESET)"
	@echo "$(YELLOW)✓  Installing prek to allow for running of pre commit hooks (compatible with pre-commit)$(RESET)"
	$(UV) run prek install -f
	@echo "$(GREEN)✓ Project initialized$(RESET)"

##@ Quality
check: ## Run all checks (format, lint, typecheck, test, terraform)
	@echo "$(YELLOW)✓  Running pre-commit hooks on all files using prek$(RESET)"
	$ prek run --all-files
	@echo "$(GREEN)✓ All checks passed$(RESET)"

##@ Build
LAMBDA_BUILD_DIR := terraform/modules/lambda/build
LAMBDA_SRC_DIR   := src/lambdas
LAMBDA_NAMES     := s3_path_resolver classify_report build_manifest split_batches aggregate_results run_textract process_document

build-lambda-artifacts: ## Build lambda handler zips and layer for Terraform
	@echo "$(YELLOW)Building lambda layer...$(RESET)"
	rm -rf $(LAMBDA_BUILD_DIR)/bluetail_layer
	mkdir -p $(LAMBDA_BUILD_DIR)/bluetail_layer/python
	$(UV) build --wheel --out-dir $(LAMBDA_BUILD_DIR)
	$(UV) pip install --no-deps --target $(LAMBDA_BUILD_DIR)/bluetail_layer/python $(LAMBDA_BUILD_DIR)/bluetail_poc-*.whl
	python3 -c "import tomllib,pathlib; print('\n'.join(tomllib.load(pathlib.Path('pyproject.toml').open('rb'))['project']['dependencies']))" \
		| $(UV) pip install --target $(LAMBDA_BUILD_DIR)/bluetail_layer/python --python-platform x86_64-unknown-linux-gnu --python-version 3.12 -r /dev/stdin
	cp -r config $(LAMBDA_BUILD_DIR)/bluetail_layer/python/config
	cd $(LAMBDA_BUILD_DIR)/bluetail_layer && zip -qr ../bluetail_layer.zip python/
	@echo "$(YELLOW)Building lambda handler zips...$(RESET)"
	@for name in $(LAMBDA_NAMES); do \
		rm -rf $(LAMBDA_BUILD_DIR)/staging/$$name; \
		mkdir -p $(LAMBDA_BUILD_DIR)/staging/$$name; \
		cp $(LAMBDA_SRC_DIR)/$$name/handler.py $(LAMBDA_BUILD_DIR)/staging/$$name/; \
		cd $(LAMBDA_BUILD_DIR)/staging/$$name && zip -qr ../../$$name.zip handler.py && cd $(CURDIR); \
	done
	@echo "$(GREEN)✓ Lambda artifacts built$(RESET)"

##@ Deploy
deploy-dev: build-lambda-artifacts ## Build artifacts and deploy to dev
	terraform -chdir=terraform/live/dev apply -var-file=dev.tfvars

##@ Utilities
clean: ## Clean build artifacts
	rm -rf .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage
	rm -rf dist build *.egg-info
	rm -rf $(LAMBDA_BUILD_DIR)
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	@echo "$(GREEN)✓ Cleaned$(RESET)"
