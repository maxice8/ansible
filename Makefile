SHELL := /bin/sh
.SHELLFLAGS := -eu -c
.DEFAULT_GOAL := help

PYINFRA ?= .venv/bin/pyinfra
PYTHON ?= python3

.PHONY: help deploy dry test secret lint push

help:
	@printf '%s\n' \
		'Mashu Pyinfra + Podman Quadlets workflow' \
		'  make deploy [TASKS=a,b]         Apply configuration to Mashu' \
		'  make dry [TASKS=a,b]            Preview changes without applying' \
		'  make test                       Verify SSH, containers, and HTTPS endpoints' \
		'  make secret service=<service>   Update an encrypted SOPS secret' \
		'  make lint                       Run ruff lint checks' \
		'  make push                       Push Git commits' \
		'' \
		'Secret services:'
	@$(PYTHON) scripts/update_secret.py --list

deploy:
	@TASKS='$(TASKS)' $(PYINFRA) --sudo -y inventory.py deploy.py

dry:
	@TASKS='$(TASKS)' $(PYINFRA) --dry --sudo inventory.py deploy.py

test:
	@for url in \
		https://id.maxice8.com/healthz \
		https://git.maxice8.com/api/healthz \
		https://share.mashu.maxice8.com/api/health \
		https://pomerium.maxice8.com/ping \
		https://argus.mashu.maxice8.com \
		https://syncthing.mashu.maxice8.com \
		https://backrest.mashu.maxice8.com \
		https://netdata.mashu.maxice8.com; do \
		code=$$(curl -sS -o /dev/null -w '%{http_code}' --max-time 10 "$$url" || echo ERR); \
		printf '%s %s\n' "$$code" "$$url"; \
		case "$$code" in 200|204|302) ;; *) exit 1 ;; esac; \
	done
	@ssh -o BatchMode=yes -o ConnectTimeout=10 mashu 'sudo podman ps --format "{{.Names}}\t{{.Status}}" && systemctl --failed --no-pager'

secret:
	@$(PYTHON) scripts/update_secret.py "$(service)"

lint:
	@ruff check .

push:
	@git push
