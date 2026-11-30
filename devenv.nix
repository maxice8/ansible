# Workstation tools for Pyinfra deployments and encrypted secret editing.
{ pkgs, ... }:
{
  packages = with pkgs; [
    python3
    pre-commit
    git
    gnumake
    openssh
    curl
    age
    sops
    ruff
    gitleaks
  ];
}
