SHELL := /bin/sh
.SHELLFLAGS := -eu -c
.DEFAULT_GOAL := help

PYTHON ?= python3
ARCH ?= arm64
DRY_RUN_FLAG = $(if $(filter 1 true yes,$(dry_run)),--dry-run)

ifeq ($(firstword $(MAKECMDGOALS)),update)
ifneq ($(words $(MAKECMDGOALS)),3)
$(error Usage: make update <service> <version> [dry_run=1])
endif
service := $(word 2,$(MAKECMDGOALS))
version := $(word 3,$(MAKECMDGOALS))
ifneq ($(filter help list check-updates update secret lint test build deploy bootc-upgrade bootstrap,$(service) $(version)),)
$(error Service and version must not be Make command names)
endif
.PHONY: $(service) $(version)
$(service) $(version): ; @:
endif

.PHONY: help list check-updates update secret lint test build deploy bootc-upgrade bootstrap

help:
	@printf '%s\n' \
		'Mashu Fedora bootc + Pyinfra + Podman Quadlets helpers' \
		'  make build HOST=<host>             Build git.maxice8.com/max/<host>:latest ($(ARCH)) from rootfs/<host>' \
		'  make deploy                        Deploy Quadlets, secrets, and firewall rules' \
		'  make bootc-upgrade [HOST=mashu]    Run bootc upgrade on host (default: mashu)' \
		'  make bootstrap                     Show pristine host bootc bootstrap usage' \
		'  make update <service> <version>    Update a pinned version and commit' \
		'    Add dry_run=1 to preview without writing.' \
		'  make check-updates                 Validate component version mappings' \
		'  make secret                        Edit secrets/mashu.sops.yaml in SOPS' \
		'  make lint                          Run ruff lint and format checks' \
		'  make test                          Run unit tests' \
		'' \
		'Versioned services:'
	@$(PYTHON) scripts/update_component.py --list

list:
	@$(PYTHON) scripts/update_component.py --list

build:
	@if [ -z "$(HOST)" ]; then echo "Usage: make build HOST=<host>" >&2; exit 2; fi
	@if [ ! -d "rootfs/$(HOST)" ]; then echo "Unknown HOST: rootfs/$(HOST) not found" >&2; exit 2; fi
	@podman build --platform linux/$(ARCH) --build-arg HOST="$(HOST)" -t "$(if $(IMAGE_TAG),$(IMAGE_TAG),git.maxice8.com/max/$(HOST):latest)" -f Containerfile .

deploy:
	@pyinfra --sudo inventory.py deploy.py

bootc-upgrade:
	@ssh "$(or $(HOST),mashu)" sudo bootc upgrade

bootstrap:
	@./scripts/bootstrap_bootc.sh --help

check-updates:
	@$(PYTHON) scripts/update_component.py --check

update:
	@$(PYTHON) scripts/update_component.py $(DRY_RUN_FLAG) "$(service)" "$(version)"

secret:
	@SOPS_AGE_KEY_FILE=$${SOPS_AGE_KEY_FILE:-.age-key.txt} sops secrets/mashu.sops.yaml

lint:
	@ruff check .
	@ruff format --check .

test:
	@$(PYTHON) -m unittest discover -s tests -v
