# --- Configuration & Variables ---

# Python Environment
VENV := $(shell ls -1 -d .venv venv 2> /dev/null | head -1)
PYTHON := $(abspath $(VENV)/bin/python3)

# Docker Configuration
IMAGE_NAME := searchgov-spider
DOCKERFILE := DockerFile.dev
ENV_FILE := .env.development
VOLUME_PROJECT_ROOT := $(PWD):/usr/src/searchgov-spider
CRAWLER_DIR := /usr/src/searchgov-spider/search_gov_crawler

# Container Names
SCRAPY_SCHEDULER_CONTAINER := spider-scrapy-scheduler
SITEMAP_MONITOR_CONTAINER := spider-sitemap-monitor

# --- Setup & Maintenance ---

.PHONY: project-requirements
project-requirements:
	@if [ -z "$(VENV)" ]; then echo "Error: Virtual environment (.venv or venv) not found."; exit 1; fi
	$(PYTHON) -m pip install --upgrade pip
	$(PYTHON) -m pip install -r requirements.txt

.PHONY: check-jsonnet
check-jsonnet:
	@command -v jsonnet >/dev/null 2>&1 || { \
		echo "Error: jsonnet is not installed. Please install it first." >&2; \
		exit 1; \
	}
# --- Spider Manual Testing ---

WWW_GSA_GOV_CRAWL_ARGS = \
-a allowed_domains="www.gsa.gov" -a start_urls="https://www.gsa.gov" \
-a output_target="opensearch" -a depth_limit=8 -a started_by=manual_run

.PHONY: crawl-www.gsa.gov
crawl-www.gsa.gov: project-requirements
	cd search_gov_crawler && $(PYTHON) -m scrapy crawl domain_spider $(WWW_GSA_GOV_CRAWL_ARGS)

# --- Schedule Management ---

.PHONY: schedule-format
schedule-format: check-jsonnet
	cd search_gov_crawler/domains && jsonnetfmt -i *.jsonnet crawl_sites/*.libsonnet

.PHONY: schedule-generate
schedule-generate: check-jsonnet
	cd search_gov_crawler/domains && jsonnet -m . crawl-sites.jsonnet

.PHONY: schedule-markdown
schedule-markdown: project-requirements
	cd search_gov_crawler/domains && $(PYTHON) readschedule.py

.PHONY: schedule
schedule: schedule-format schedule-generate schedule-markdown

# --- Testing & Quality Assurance ---

.PHONY: test-python
tests: project-requirements
	$(PYTHON) -m pytest tests

.PHONY: coverage
coverage: project-requirements
	$(PYTHON) -m coverage run -m pytest tests
	$(PYTHON) -m coverage html

.PHONY: ruff-format
ruff-format: project-requirements
	$(PYTHON) -m ruff format --check --config ./ruff.toml --diff .

.PHONY: ruff-check
ruff-check: project-requirements
	$(PYTHON) -m ruff check --config ./ruff.toml .

.PHONY: ruff-all
ruff-all: ruff-format ruff-check

.PHONY: test-jsonnet
test-jsonnet: check-jsonnet
	jsonnet tests/jsonnet/test_all.libsonnet

.PHONY: tests
tests: test-jsonnet test-python
# --- Docker Operations ---

.PHONY: docker-build
docker-build: docker-remove-containers
	docker build -f $(DOCKERFILE) -t $(IMAGE_NAME) .

.PHONY: docker-build-no-cache
docker-build-no-cache: docker-remove-containers
	docker build --no-cache -f $(DOCKERFILE) -t $(IMAGE_NAME) .

.PHONY: docker-remove-containers
docker-remove-containers:
	docker rm -f $(SCRAPY_SCHEDULER_CONTAINER) $(SITEMAP_MONITOR_CONTAINER) 2>/dev/null || true

.PHONY: docker-run-bash
docker-run-bash:
	@if [ "$(name)" ]; then \
        echo "Entering named container: $(name)"; \
		docker exec -it $(name) /bin/bash; \
	else \
	    echo "Entering a temporary container..."; \
		docker run -it --rm --env-file $(ENV_FILE) --network host --volume $(VOLUME_PROJECT_ROOT) $(IMAGE_NAME) /bin/bash; \
	fi

.PHONY: docker-run-scrapy-scheduler
docker-run-scrapy-scheduler:
	@if [ $$(docker ps -aq -f name=$(SCRAPY_SCHEDULER_CONTAINER)) ]; then \
		echo "Starting existing container: $(SCRAPY_SCHEDULER_CONTAINER)"; \
		docker start -ai $(SCRAPY_SCHEDULER_CONTAINER); \
	else \
		echo "Running new container: $(SCRAPY_SCHEDULER_CONTAINER)"; \
		docker run -it --name $(SCRAPY_SCHEDULER_CONTAINER) --env-file $(ENV_FILE) --network host \
			--volume $(VOLUME_PROJECT_ROOT) $(IMAGE_NAME) python $(CRAWLER_DIR)/scrapy_scheduler.py; \
	fi

.PHONY: docker-run-sitemap-monitor
docker-run-sitemap-monitor:
	@if [ $$(docker ps -aq -f name=$(SITEMAP_MONITOR_CONTAINER)) ]; then \
		echo "Starting existing container: $(SITEMAP_MONITOR_CONTAINER)"; \
		docker start -ai $(SITEMAP_MONITOR_CONTAINER); \
	else \
		echo "Running new container: $(SITEMAP_MONITOR_CONTAINER)"; \
		docker run -it --name $(SITEMAP_MONITOR_CONTAINER) --env-file $(ENV_FILE) --network host \
			--volume $(VOLUME_PROJECT_ROOT) -w $(CRAWLER_DIR) $(IMAGE_NAME) python run_sitemap_monitor.py; \
	fi

.PHONY: docker-scrapy-crawl
docker-scrapy-crawl:
	docker run -it --rm --env-file $(ENV_FILE) --network host --volume $(VOLUME_PROJECT_ROOT) \
	    -w $(CRAWLER_DIR) $(IMAGE_NAME) scrapy crawl $(ARGS)
