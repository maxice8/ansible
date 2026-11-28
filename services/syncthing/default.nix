# Run Syncthing in a service image and send uptime heartbeats from the host.
# Keep device keys, configuration, indexes and synchronized files in its state directory.
{
  config,
  lib,
  pkgs,
  ...
}:
let
  syncthing = pkgs.syncthing;
  uid = toString config.users.users.syncthing.uid;
  hardening = import ../hardening.nix;
  environment = {
    HOME = "/var/lib/data/syncthing";
    SSL_CERT_FILE = "${pkgs.cacert}/etc/ssl/certs/ca-bundle.crt";
    # Nix controls upgrades; never replace a store binary through Syncthing's updater.
    STNOUPGRADE = "1";
  };
  unitSettings = {
    Unit = {
      Description = "Syncthing portable service";
      Wants = [
        "network-online.target"
      ];
      After = [
        "network-online.target"
        "userborn.service"
        "syncthing-network.service"
      ];
      Requires = [
        "syncthing-network.service"
      ];
      PartOf = [
        "syncthing-network.service"
      ];
    };
    Service = hardening // {
      Environment = lib.mapAttrsToList (name: value: "${name}=${value}") environment;
      User = uid;
      Group = uid;
      StateDirectory = "data/syncthing";
      StateDirectoryMode = "0700";
      WorkingDirectory = "/var/lib/data/syncthing";
      ExecStart = "${syncthing}/bin/syncthing serve --home=/var/lib/data/syncthing/config --gui-address=127.0.0.1:8384 --no-browser --no-restart --no-upgrade --no-port-probing";
      Restart = "on-failure";
      RestartSec = 5;
      SuccessExitStatus = [
        3
        4
      ];
      RestartForceExitStatus = [
        3
        4
      ];
      MemoryMax = "2G";
      TasksMax = 256;
      RestrictAddressFamilies = [
        "AF_UNIX"
        "AF_INET"
        "AF_INET6"
        "AF_NETLINK"
      ];
      IPAddressDeny = [ "169.254.0.0/16" ];
      SocketBindAllow = [
        "ipv4:tcp:8384"
        "ipv4:tcp:22000"
        "ipv6:tcp:22000"
        "ipv4:udp:22000"
        "ipv6:udp:22000"
        "ipv4:udp:21027"
        "ipv6:udp:21027"
      ];
    };
    Install.WantedBy = "system-manager.target";
  };
in
{
  sops.secrets.syncthing-heartbeat-url = {
    sopsFile = ../../secrets/mashu.sops.yaml;
    key = "syncthing_heartbeat_url";
  };
  environment.etc."nftables/syncthing.nft".source = ./firewall.nft;
  systemd.services.syncthing-network = import ../firewall.nix {
    inherit pkgs;
    name = "syncthing";
    policy = ./firewall.nft;
  };
  systemd.services.syncthing = import ../portable.nix {
    inherit config lib pkgs;
    name = "syncthing";
    version = syncthing.version;
    description = "Mashu Syncthing";
    settings = unitSettings;
  };
  systemd.services.syncthing-heartbeat = {
    after = [
      "syncthing.service"
      "sops-install-secrets.service"
      "syncthing-network.service"
    ];
    requires = [
      "sops-install-secrets.service"
      "syncthing-network.service"
    ];
    unitConfig.ConditionPathExists = "/var/lib/data/syncthing/config/config.xml";
    environment.CURL_CA_BUNDLE = "${pkgs.cacert}/etc/ssl/certs/ca-bundle.crt";
    script = ''
      # Read the URL inside curl, keeping its secret token out of argv and logs.
      ${pkgs.curl}/bin/curl --fail --silent --show-error --max-time 10 --output /dev/null \
        --proto '=https' --variable "heartbeat@$CREDENTIALS_DIRECTORY/url" --expand-url '{{heartbeat:trim}}'
    '';
    serviceConfig = hardening // {
      Type = "oneshot";
      User = "syncthing";
      Group = "syncthing";
      # A maintenance pause skips the ping; the external monitor still sees downtime.
      ExecCondition = "${pkgs.curl}/bin/curl --fail --silent --show-error --max-time 10 --output /dev/null http://127.0.0.1:8384/rest/noauth/health";
      LoadCredential = [ "url:${config.sops.secrets.syncthing-heartbeat-url.path}" ];
      TimeoutStartSec = 30;
    };
  };
  systemd.timers.syncthing-heartbeat = {
    wantedBy = [ "system-manager.target" ];
    timerConfig = {
      OnActiveSec = "1min";
      OnUnitActiveSec = "1min";
      AccuracySec = "5s";
    };
  };
}
