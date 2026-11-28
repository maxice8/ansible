# Run Traefik in a service image. Keep certificates and credentials outside the image.
# Apply its network policy on the host.
{
  config,
  lib,
  pkgs,
  ...
}:
let
  settings = import ./settings.nix;
  traefik = pkgs.traefik;
  uid = toString config.users.users.traefik.uid;
  hardening = import ../hardening.nix;
  staticConfig = pkgs.writeText "traefik-static.json" (builtins.toJSON settings.static);
  # The file provider requires a .yaml/.toml filename; JSON is valid YAML.
  routes = pkgs.writeText "traefik-routes.yaml" (builtins.toJSON settings.dynamic);
  unitSettings = {
    Unit = {
      Description = "Traefik portable service";
      Wants = [
        "network-online.target"
      ];
      After = [
        "network-online.target"
        "userborn.service"
        "sops-install-secrets.service"
        "traefik-network.service"
      ];
      Requires = [
        "sops-install-secrets.service"
        "traefik-network.service"
      ];
      PartOf = [
        "traefik-network.service"
      ];
    };
    Service = hardening // {
      Environment = [
        "CF_DNS_API_TOKEN_FILE=/run/credentials/traefik.service/cloudflare-token"
        "SSL_CERT_FILE=${pkgs.cacert}/etc/ssl/certs/ca-bundle.crt"
      ];
      User = uid;
      Group = uid;
      StateDirectory = "data/traefik";
      StateDirectoryMode = "0700";
      LoadCredential = [ "cloudflare-token:${config.sops.secrets.cloudflare-dns-token.path}" ];
      ExecStart = "${traefik}/bin/traefik --configFile=${staticConfig}";
      Restart = "on-failure";
      RestartSec = 5;
      MemoryMax = "256M";
      TasksMax = 128;
      # Only the public low ports require this capability.
      CapabilityBoundingSet = "CAP_NET_BIND_SERVICE";
      AmbientCapabilities = "CAP_NET_BIND_SERVICE";
      SocketBindAllow = [
        "ipv4:tcp:80"
        "ipv6:tcp:80"
        "ipv4:tcp:443"
        "ipv6:tcp:443"
        "ipv4:tcp:9080"
      ];
    };
    Install.WantedBy = "system-manager.target";
  };
in
{
  sops.secrets.cloudflare-dns-token = {
    sopsFile = ../../secrets/mashu.sops.yaml;
    key = "cloudflare_dns_api_token";
    restartUnits = [ "traefik.service" ];
  };

  environment.etc."nftables/traefik.nft".source = ./firewall.nft;
  systemd.services.traefik-network = import ../firewall.nix {
    inherit pkgs;
    name = "traefik";
    policy = ./firewall.nft;
  };
  systemd.services.traefik = import ../portable.nix {
    inherit config lib pkgs;
    name = "traefik";
    version = traefik.version;
    description = "Mashu Traefik";
    settings = unitSettings;
    symlinks = [
      {
        object = routes;
        symlink = "etc/traefik/routes.yaml";
      }
    ];
  };
}
