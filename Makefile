SHELL := /bin/sh
.SHELLFLAGS := -eu -c
.DEFAULT_GOAL := help

ARCH ?= arm64

.PHONY: help secret lint test build bootc-upgrade bootstrap

help:
	@printf '%s\n' \
		'Mashu Fedora bootc + Podman Quadlets helpers' \
		'  make build HOST=<host>             Build git.maxice8.com/max/<host>:latest ($(ARCH)) from rootfs/<host>' \
		'  make bootc-upgrade [HOST=mashu]    Run bootc upgrade on host (default: mashu)' \
		'  make bootstrap                     Show pristine host bootc bootstrap usage' \
		'  make secret [HOST=mashu]           Edit secrets for a host in SOPS' \
		'  make lint                          Run shellcheck on shell scripts' \
		'  make test                          Run unit tests'

build:
	@if [ -z "$(HOST)" ]; then echo "Usage: make build HOST=<host>" >&2; exit 2; fi
	@if [ ! -d "rootfs/$(HOST)" ]; then echo "Unknown HOST: rootfs/$(HOST) not found" >&2; exit 2; fi
	@podman build --platform linux/$(ARCH) --build-arg HOST="$(HOST)" -t "$(if $(IMAGE_TAG),$(IMAGE_TAG),git.maxice8.com/max/$(HOST):latest)" -f Containerfile .

bootc-upgrade:
	@ssh "$(or $(HOST),mashu)" sudo bootc upgrade

bootstrap:
	@./scripts/bootstrap_bootc.sh --help

secret:
	@SOPS_AGE_KEY_FILE=$${SOPS_AGE_KEY_FILE:-.age-key.txt} sops rootfs/$(or $(HOST),mashu)/usr/share/homelab/secrets.sops.yaml

lint:
	@shellcheck scripts/*.sh tests/*.sh rootfs/*/usr/libexec/homelab/*

test:
	@./tests/test_bootc_image.sh
