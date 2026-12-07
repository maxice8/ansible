SHELL := /bin/sh
.SHELLFLAGS := -eu -c
.DEFAULT_GOAL := help

PYTHON ?= python3
ARCH ?= arm64

.PHONY: help requirements secret lint test build deploy bootc-upgrade bootstrap

help:
	@printf '%s\n' \
		'Mashu Fedora bootc + Pyinfra + Podman Quadlets helpers' \
		'  make build HOST=<host>             Build git.maxice8.com/max/<host>:latest ($(ARCH)) from rootfs/<host>' \
		'  make deploy                        Deploy Quadlets, secrets, and firewall rules' \
		'  make bootc-upgrade [HOST=mashu]    Run bootc upgrade on host (default: mashu)' \
		'  make bootstrap                     Show pristine host bootc bootstrap usage' \
		'  make requirements                  Compile requirements.txt from requirements.in with uv' \
		'  make secret                        Edit secrets/mashu.sops.yaml in SOPS' \
		'  make lint                          Run ruff lint and format checks' \
		'  make test                          Run unit tests'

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

requirements:
	@uv pip compile requirements.in --universal --python-version 3.12 --custom-compile-command "make requirements" -o requirements.txt

secret:
	@SOPS_AGE_KEY_FILE=$${SOPS_AGE_KEY_FILE:-.age-key.txt} sops secrets/mashu.sops.yaml

lint:
	@ruff check .
	@ruff format --check .

test:
	@$(PYTHON) -m unittest discover -s tests -v
