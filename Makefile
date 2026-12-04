SHELL := /bin/sh
.SHELLFLAGS := -eu -c
.DEFAULT_GOAL := help

PYTHON ?= python3
DRY_RUN_FLAG = $(if $(filter 1 true yes,$(dry_run)),--dry-run)

ifeq ($(firstword $(MAKECMDGOALS)),update)
ifneq ($(words $(MAKECMDGOALS)),3)
$(error Usage: make update <service> <version> [dry_run=1])
endif
service := $(word 2,$(MAKECMDGOALS))
version := $(word 3,$(MAKECMDGOALS))
ifneq ($(filter help list check-updates update secret lint test build-extensions,$(service) $(version)),)
$(error Service and version must not be Make command names)
endif
.PHONY: $(service) $(version)
$(service) $(version): ; @:
endif

.PHONY: help list check-updates update secret lint test build-extensions

help:
	@printf '%s\n' \
		'Mashu Ubuntu + systemd-sysext/confext + Podman Quadlets helpers' \
		'  make build-extensions              Build mashu.raw and mashu-etc.raw images' \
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

build-extensions:
	@$(PYTHON) scripts/build_extensions.py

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
