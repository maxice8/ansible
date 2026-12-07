SHELL := /bin/sh
.SHELLFLAGS := -eu -c
.DEFAULT_GOAL := help

ARCH ?= arm64
VM_ARCH ?= $(shell uname -m | sed 's/x86_64/amd64/;s/aarch64/arm64/')
VM_MEMORY ?= 4G
VM_VCPUS ?= 2

.PHONY: help secret lint test build vm bootc-upgrade bootstrap

help:
	@printf '%s\n' \
		'Mashu Fedora bootc + Podman Quadlets helpers' \
		'  make build HOST=<host>             Build git.maxice8.com/max/<host>:latest ($(ARCH)) from rootfs/<host>' \
		'  make vm [HOST=mashu]               Build local image ($(VM_ARCH)) and start an ephemeral bcvk VM' \
		'  make bootc-upgrade [HOST=mashu]    Run bootc upgrade on host (default: mashu)' \
		'  make bootstrap                     Show pristine host bootc bootstrap usage' \
		'  make secret [HOST=mashu]           Edit secrets for a host in SOPS' \
		'  make lint                          Run shellcheck on shell scripts' \
		'  make test                          Run unit tests'

build:
	@if [ -z "$(HOST)" ]; then echo "Usage: make build HOST=<host>" >&2; exit 2; fi
	@if [ ! -d "rootfs/$(HOST)" ]; then echo "Unknown HOST: rootfs/$(HOST) not found" >&2; exit 2; fi
	@podman build --platform linux/$(ARCH) --build-arg HOST="$(HOST)" -t "$(if $(IMAGE_TAG),$(IMAGE_TAG),git.maxice8.com/max/$(HOST):latest)" -f Containerfile .

vm:
	@if ! command -v bcvk >/dev/null 2>&1; then \
		echo "bcvk is required for make vm (install bootc-virtualization-kit)" >&2; \
		exit 1; \
	fi
	@$(MAKE) build HOST="$(or $(HOST),mashu)" ARCH="$(VM_ARCH)" IMAGE_TAG="localhost/$(or $(HOST),mashu):vm-base"
	@printf '%s\n' \
		'FROM localhost/$(or $(HOST),mashu):vm-base' \
		'RUN printf "%s\n" "PermitRootLogin prohibit-password" "AllowUsers root" >/etc/ssh/sshd_config.d/00-bcvk.conf' \
		| podman build --platform "linux/$(VM_ARCH)" -t "localhost/$(or $(HOST),mashu):vm" -f - .
	@bcvk ephemeral run-ssh --memory "$(VM_MEMORY)" --vcpus "$(VM_VCPUS)" "localhost/$(or $(HOST),mashu):vm"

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
