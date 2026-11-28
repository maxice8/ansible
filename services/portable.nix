# Build and run a Nix portable service image with a systemd unit on the host.
# System Manager starts the unit and restarts it when its configuration changes.
{
  config,
  lib,
  pkgs,
  name,
  version,
  description,
  settings,
  symlinks ? [ ],
}:
let
  unit = pkgs.writeText "${name}.service" (
    lib.generators.toINI { listsAsDuplicateKeys = true; } settings
  );
  image = pkgs.portableService {
    pname = name;
    inherit version description;
    units = [ unit ];
    symlinks = symlinks ++ [
      # Pre-create the host state mountpoint in the read-only image.
      {
        object = unit;
        symlink = "var/lib/data/${name}/.image-unit";
      }
    ];
  };
in
{
  wantedBy = [ settings.Install.WantedBy ];
  restartTriggers = [ config.environment.etc."homelab/resolv.conf".source ];
  unitConfig = settings.Unit // {
    After = settings.Unit.After ++ [ "unbound.service" ];
    Wants = (settings.Unit.Wants or [ ]) ++ [ "unbound.service" ];
  };
  serviceConfig = settings.Service // {
    RootImage = "${image}/${name}_${image.version}.raw";
    # Mount /proc, /sys and /dev inside the image.
    MountAPIVFS = true;
    # Connect the image to the host journal sockets.
    BindLogSockets = true;
    BindReadOnlyPaths = (settings.Service.BindReadOnlyPaths or [ ]) ++ [
      "/etc/machine-id"
      "/etc/homelab/resolv.conf:/etc/resolv.conf"
    ];
  };
}
