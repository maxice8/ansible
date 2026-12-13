SHELL := /bin/sh
.SHELLFLAGS := -eu -c
.DEFAULT_GOAL := help

HOST ?= mashu
ARCH ?= arm64
VM_ARCH ?= $(shell uname -m | sed 's/x86_64/amd64/;s/aarch64/arm64/')
VM_MEMORY ?= 4G
VM_VCPUS ?= 2

.PHONY: help secret lint test build vm bootc-upgrade

help:
	@printf '%s\n' \
		'Mashu Fedora bootc + Podman Quadlets helpers' \
		'  make build [HOST=mashu]            Build git.maxice8.com/max/<host>:latest ($(ARCH)) from rootfs/<host>' \
		'  make vm [HOST=mashu]               Build local image ($(VM_ARCH)) and start an ephemeral bcvk VM' \
		'  make bootc-upgrade [HOST=mashu]    Run bootc upgrade on host (default: mashu)' \
		'  make secret [HOST=mashu]           Edit secrets for a host in SOPS' \
		'  make lint                          Run shellcheck on shell scripts' \
		'  make test                          Run unit tests'

build:
	@if [ ! -d "rootfs/$(HOST)" ]; then echo "Unknown HOST: rootfs/$(HOST) not found" >&2; exit 2; fi
	@podman build --platform linux/$(ARCH) --build-arg HOST="$(HOST)" -t "$(if $(IMAGE_TAG),$(IMAGE_TAG),git.maxice8.com/max/$(HOST):latest)" -f Containerfile .

vm:
	@if ! command -v bcvk >/dev/null 2>&1; then \
		echo "bcvk is required for make vm (install bootc-virtualization-kit)" >&2; \
		exit 1; \
	fi
	@$(MAKE) build HOST="$(HOST)" ARCH="$(VM_ARCH)" IMAGE_TAG="localhost/$(HOST):vm-base"
	@printf '%s\n' \
		'FROM localhost/$(HOST):vm-base' \
		'RUN printf "%s\n" "PermitRootLogin prohibit-password" "AllowUsers root" >/etc/ssh/sshd_config.d/00-bcvk.conf' \
		| podman build --platform "linux/$(VM_ARCH)" -t "localhost/$(HOST):vm" -f - .
	@bcvk ephemeral run-ssh --memory "$(VM_MEMORY)" --vcpus "$(VM_VCPUS)" "localhost/$(HOST):vm"

bootc-upgrade:
	@ssh "$(HOST)" sudo bootc upgrade

secret:
	@SOPS_AGE_KEY_FILE=$${SOPS_AGE_KEY_FILE:-.age-key.txt} sops rootfs/$(HOST)/usr/share/homelab/secrets.sops.yaml

lint:
	@shellcheck scripts/*.sh tests/*.sh rootfs/*/usr/libexec/homelab/*

test:
	@./tests/test_bootc_image.sh
