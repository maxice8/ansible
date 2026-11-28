"""Check Mashu continuity: python -m tests.test_vps."""

from scripts.vps_checks import (
    RECOVERY_HOST,
    SSH_OPTIONS,
    TAILSCALE_HOST,
    NoRedirect,
    check_access,
    check_health,
    check_redirect,
    check_stability,
    check_storage,
    main,
    ssh,
)

__all__ = [
    "RECOVERY_HOST",
    "SSH_OPTIONS",
    "TAILSCALE_HOST",
    "NoRedirect",
    "check_access",
    "check_health",
    "check_redirect",
    "check_stability",
    "check_storage",
    "main",
    "ssh",
]

if __name__ == "__main__":
    main()
