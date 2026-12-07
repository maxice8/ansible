SHELL := /bin/sh
.SHELLFLAGS := -eu -c
.DEFAULT_GOAL := help

PYTHON ?= python3
ARCH ?= arm64

.PHONY: help requirements secret lint test build bootc-upgrade bootstrap

help:
	@printf '%s\n' \
		'Mashu Fedora bootc + Podman Quadlets helpers' \
		'  make build HOST=<host>             Build git.maxice8.com/max/<host>:latest ($(ARCH)) from rootfs/<host>' \
		'  make bootc-upgrade [HOST=mashu]    Run bootc upgrade on host (default: mashu)' \
		'  make bootstrap                     Show pristine host bootc bootstrap usage' \
		'  make requirements                  Compile requirements.txt from requirements.in with uv' \
		'  make secret [HOST=mashu]           Edit secrets for a host in SOPS' \
		'  make lint                          Run ruff and shellcheck checks' \
		'  make test                          Run unit tests'

build:
	@if [ -z "$(HOST)" ]; then echo "Usage: make build HOST=<host>" >&2; exit 2; fi
	@if [ ! -d "rootfs/$(HOST)" ]; then echo "Unknown HOST: rootfs/$(HOST) not found" >&2; exit 2; fi
	@podman build --platform linux/$(ARCH) --build-arg HOST="$(HOST)" -t "$(if $(IMAGE_TAG),$(IMAGE_TAG),git.maxice8.com/max/$(HOST):latest)" -f Containerfile .

bootc-upgrade:
	@ssh "$(or $(HOST),mashu)" sudo bootc upgrade

bootstrap:
	@./scripts/bootstrap_bootc.sh --help

requirements:
	@uv pip compile requirements.in --universal --python-version 3.12 --custom-compile-command "make requirements" -o requirements.txt

secret:
	@SOPS_AGE_KEY_FILE=$${SOPS_AGE_KEY_FILE:-.age-key.txt} sops rootfs/$(or $(HOST),mashu)/usr/share/homelab/secrets.sops.yaml

lint:
	@ruff check . rootfs/*/usr/libexec/homelab/backup-capture
	@ruff format --check . rootfs/*/usr/libexec/homelab/backup-capture
	@shellcheck scripts/*.sh rootfs/*/usr/libexec/homelab/sync-secrets

test:
	@$(PYTHON) -m unittest discover -s tests -v
