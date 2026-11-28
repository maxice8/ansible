# Run Forgejo in a service image. Keep repositories and credentials outside the image.
# Forgejo creates Git hooks when the web service starts.
{
  config,
  lib,
  pkgs,
  ...
}:
let
  forgejo = pkgs.callPackage ../../pkgs/forgejo.nix { };
  uid = toString config.users.users.forgejo.uid;
  command = "${forgejo}/bin/forgejo --work-path /var/lib/data/forgejo --custom-path /var/lib/data/forgejo/gitea --config %d/app.ini";
  hardening = import ../hardening.nix;
  environment = {
    PATH = lib.makeBinPath [
      pkgs.bash
      pkgs.git
      pkgs.git-lfs
      pkgs.openssh
      pkgs.gnupg
      pkgs.gzip
      pkgs.coreutils
    ];
    HOME = "/var/lib/data/forgejo/gitea/git";
    GITEA_WORK_DIR = "/var/lib/data/forgejo";
    GITEA_CUSTOM = "/var/lib/data/forgejo/gitea";
    SSL_CERT_FILE = "${pkgs.cacert}/etc/ssl/certs/ca-bundle.crt";
  };
  # Git hooks use /usr/bin/env bash; Git and SSH also need a shell and passwd lookup.
  passwd = pkgs.writeText "forgejo-passwd" "forgejo:x:${uid}:${uid}:Forgejo:/var/lib/data/forgejo/gitea/git:/bin/sh\n";
  group = pkgs.writeText "forgejo-group" "forgejo:x:${uid}:\n";
  unitSettings = {
    Unit = {
      Description = "Forgejo portable service";
      Wants = [
        "network-online.target"
      ];
      After = [
        "network-online.target"
        "userborn.service"
        "sops-install-secrets.service"
        "forgejo-network.service"
      ];
      Requires = [
        "sops-install-secrets.service"
        "forgejo-network.service"
      ];
      PartOf = [
        "forgejo-network.service"
      ];
    };
    Service = hardening // {
      Environment = lib.mapAttrsToList (name: value: "${name}=${value}") environment;
      User = uid;
      Group = uid;
      StateDirectory = "data/forgejo";
      StateDirectoryMode = "0700";
      WorkingDirectory = "/var/lib/data/forgejo";
      LoadCredential = [ "app.ini:${config.sops.secrets.forgejo-config.path}" ];
      ExecStartPre = [ "${command} migrate" ];
      ExecStart = "${command} web";
      ExecStartPost = "${pkgs.curl}/bin/curl --fail --silent --show-error --noproxy '*' --output /dev/null --retry 20 --retry-connrefused --retry-delay 1 --retry-max-time 20 --max-time 2 http://127.0.0.1:3000/api/healthz";
      Restart = "on-failure";
      RestartSec = 5;
      MemoryMax = "1G";
      TasksMax = 256;
      RestrictAddressFamilies = [
        "AF_UNIX"
        "AF_INET"
        "AF_INET6"
        "AF_NETLINK"
      ];
      SocketBindAllow = [
        "ipv4:tcp:3000"
        "ipv4:tcp:2222"
        "ipv6:tcp:2222"
      ];
    };
    Install.WantedBy = "system-manager.target";
  };
in
{
  sops.secrets.forgejo-config = {
    sopsFile = ../../secrets/mashu.sops.yaml;
    key = "forgejo_app_ini";
    restartUnits = [ "forgejo.service" ];
  };
  environment.etc."nftables/forgejo.nft".source = ./firewall.nft;
  systemd.services.forgejo-network = import ../firewall.nix {
    inherit pkgs;
    name = "forgejo";
    policy = ./firewall.nft;
  };
  systemd.services.forgejo = import ../portable.nix {
    inherit config lib pkgs;
    name = "forgejo";
    version = forgejo.version;
    description = "Mashu Forgejo";
    settings = unitSettings;
    symlinks = [
      {
        object = "${pkgs.bash}/bin/sh";
        symlink = "bin/sh";
      }
      {
        object = "${pkgs.coreutils}/bin/env";
        symlink = "usr/bin/env";
      }
      {
        object = passwd;
        symlink = "etc/passwd";
      }
      {
        object = group;
        symlink = "etc/group";
      }
    ];
  };
}
