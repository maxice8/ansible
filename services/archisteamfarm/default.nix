# Run ArchiSteamFarm in a service image. Keep bot data outside the image.
# Allow Steam connections to public addresses. Block other host and private services.
{
  config,
  lib,
  pkgs,
  ...
}:
let
  asf = pkgs.callPackage ../../pkgs/archisteamfarm.nix { };
  uid = toString config.users.users.archisteamfarm.uid;
  hardening = import ../hardening.nix;
  environment = {
    HOME = "/var/lib/data/archisteamfarm";
    ASPNETCORE_URLS = "http://127.0.0.1:1242";
    SSL_CERT_FILE = "${pkgs.cacert}/etc/ssl/certs/ca-bundle.crt";
    DOTNET_CLI_TELEMETRY_OPTOUT = "1";
    DOTNET_EnableDiagnostics = "0";
  };
  unitSettings = {
    Unit = {
      Description = "ArchiSteamFarm portable service";
      Wants = [
        "network-online.target"
      ];
      After = [
        "network-online.target"
        "userborn.service"
        "archisteamfarm-network.service"
      ];
      Requires = [
        "archisteamfarm-network.service"
      ];
      PartOf = [
        "archisteamfarm-network.service"
      ];
    };
    Service = hardening // {
      Environment = lib.mapAttrsToList (name: value: "${name}=${value}") environment;
      User = uid;
      Group = uid;
      StateDirectory = "data/archisteamfarm";
      StateDirectoryMode = "0700";
      WorkingDirectory = "/var/lib/data/archisteamfarm";
      ExecStartPre = "${pkgs.coreutils}/bin/ln -sfn /etc/archisteamfarm/www /var/lib/data/archisteamfarm/www";
      ExecStart = "${asf}/bin/ArchiSteamFarm --path=/var/lib/data/archisteamfarm --no-restart";
      Restart = "always";
      RestartSec = 5;
      MemoryMax = "512M";
      TasksMax = 256;
      RestrictAddressFamilies = [
        "AF_UNIX"
        "AF_INET"
        "AF_INET6"
        "AF_NETLINK"
      ];
      SocketBindAllow = [ "ipv4:tcp:1242" ];
    };
    Install.WantedBy = "system-manager.target";
  };
in
{
  environment.etc."nftables/archisteamfarm.nft".source = ./firewall.nft;
  systemd.services.archisteamfarm-network = import ../firewall.nix {
    inherit pkgs;
    name = "archisteamfarm";
    policy = ./firewall.nft;
  };
  systemd.services.archisteamfarm = import ../portable.nix {
    inherit config lib pkgs;
    name = "archisteamfarm";
    version = asf.version;
    description = "Mashu ArchiSteamFarm";
    settings = unitSettings;
    symlinks = [
      {
        object = "${asf}/lib/ASF/www";
        symlink = "etc/archisteamfarm/www";
      }
    ];
  };
}
