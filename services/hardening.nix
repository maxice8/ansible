# Set shared systemd isolation options for application units.
# Each unit must declare its user, writable paths and network policy.
{
  # Block privilege gains through exec, including setuid programs and file capabilities.
  NoNewPrivileges = true;
  # Remove all Linux capabilities; a unit needing one must explicitly override this.
  CapabilityBoundingSet = "";
  # Make the filesystem read-only, except systemd-managed state and explicit exceptions.
  ProtectSystem = "strict";
  # Hide /home, /root and /run/user from the service.
  ProtectHome = true;
  # Give the service private /tmp and /var/tmp directories.
  PrivateTmp = true;
  # Expose a minimal /dev without access to host physical devices.
  PrivateDevices = true;
  # Prevent writes to kernel settings such as /proc/sys.
  ProtectKernelTunables = true;
  # Prevent loading or unloading kernel modules.
  ProtectKernelModules = true;
  # Make the cgroup hierarchy read-only inside the service.
  ProtectControlGroups = true;
  # Prevent creating files with setuid or setgid permission bits.
  RestrictSUIDSGID = true;
  # Remove group/other permissions from newly created files and directories.
  UMask = "0077";
  # Block kernel-log reads, new namespaces, realtime scheduling and ABI changes.
  ProtectKernelLogs = true;
  RestrictNamespaces = true;
  RestrictRealtime = true;
  LockPersonality = true;
  SystemCallArchitectures = "native";
  # Block link-local metadata addresses by default; services may refine this.
  IPAddressDeny = [
    "169.254.0.0/16"
    "fe80::/10"
  ];
  # Deny named TCP and UDP port binds; allow port zero for outbound clients and explicit listeners.
  SocketBindDeny = [
    "ipv4:tcp:1-65535"
    "ipv6:tcp:1-65535"
    "ipv4:udp:1-65535"
    "ipv6:udp:1-65535"
  ];
}
