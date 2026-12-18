#!/usr/bin/env bash
# Validate cross-file invariants for Mashu rootfs Quadlets, configs, and secrets.
set -euo pipefail

REPO_ROOT=$(cd "$(dirname "$0")/.." && pwd)
MASHU_ROOT="$REPO_ROOT/rootfs/mashu"
QUADLET_DIR="$MASHU_ROOT/usr/share/containers/systemd"
HOMELAB_DIR="$MASHU_ROOT/usr/share/homelab"
SYSTEMD_DIR="$MASHU_ROOT/usr/lib/systemd/system"

fail() {
  echo "FAIL: $1" >&2
  exit 1
}

assert_file() {
  [ -f "$1" ] || fail "$2"
}

assert_contains() {
  grep -qF "$2" "$1" || fail "Expected '$2' in $1"
}

test_homelab_configs_parse() {
  local yaml_count=0 json_count=0 path

  while IFS= read -r -d '' path; do
    yaml_count=$((yaml_count + 1))
    if [[ "$path" == "$HOMELAB_DIR/falco/rules.yaml" ]]; then
      yq -e 'tag == "!!seq"' "$path" >/dev/null || fail "Invalid YAML sequence: $path"
    else
      yq -e 'tag == "!!map"' "$path" >/dev/null || fail "Invalid YAML mapping: $path"
    fi
  done < <(find "$HOMELAB_DIR" -name '*.yaml' ! -name 'secrets.sops.yaml' -print0 | sort -z)
  [ "$yaml_count" -gt 0 ] || fail "Expected YAML config files under $HOMELAB_DIR"

  while IFS= read -r -d '' path; do
    json_count=$((json_count + 1))
    jq -e 'type == "object"' "$path" >/dev/null || fail "Invalid JSON object: $path"
  done < <(find "$HOMELAB_DIR" -name '*.json' -print0 | sort -z)
  [ "$json_count" -gt 0 ] || fail "Expected JSON config files under $HOMELAB_DIR"

  echo "test_homelab_configs_parse ... ok ($yaml_count YAML, $json_count JSON)"
}

test_quadlet_references_exist() {
  local count=0 container name raw_line line net src rel

  for container in "$QUADLET_DIR"/*.container; do
    [ -e "$container" ] || continue
    count=$((count + 1))
    name=$(basename "$container")
    while IFS= read -r raw_line; do
      line="${raw_line#"${raw_line%%[![:space:]]*}"}"
      case "$line" in
        Network=*)
          net="${line#Network=}"
          assert_file "$QUADLET_DIR/$net" "Missing $net for $name"
          ;;
        Volume=*)
          src="${line#Volume=}"
          src="${src%%:*}"
          case "$src" in
            *.volume)
              assert_file "$QUADLET_DIR/$src" "Missing $src for $name"
              ;;
            /usr/share/homelab/*)
              rel="${src#/usr/share/homelab/}"
              assert_file "$HOMELAB_DIR/$rel" "Missing $src for $name"
              ;;
          esac
          ;;
      esac
    done < "$container"
  done
  [ "$count" -gt 0 ] || fail "No container Quadlets found under $QUADLET_DIR"

  echo "test_quadlet_references_exist ... ok ($count containers)"
}

read_sync_array() {
  awk -v name="$1" '
    $0 ~ "^" name "=\\(" { in_arr=1; next }
    in_arr && /^\)/ { exit }
    in_arr { for (i = 1; i <= NF; i++) print $i }
  ' "$MASHU_ROOT/usr/libexec/homelab/sync-secrets"
}

test_secrets_match_sync_script() {
  local podman_secrets host_creds container_secrets="" unit_creds=""
  local container unit unit_base raw_line line secret cred prefix instances instance resolved key sops_keys
  podman_secrets=$(read_sync_array PODMAN_SECRETS)
  host_creds=$(read_sync_array HOST_CREDENTIALS)
  [ -n "$podman_secrets" ] || fail "Empty PODMAN_SECRETS in sync-secrets"
  [ -n "$host_creds" ] || fail "Empty HOST_CREDENTIALS in sync-secrets"

  for container in "$QUADLET_DIR"/*.container; do
    [ -e "$container" ] || continue
    while IFS= read -r raw_line; do
      line="${raw_line#"${raw_line%%[![:space:]]*}"}"
      if [[ "$line" == Secret=* ]]; then
        secret="${line#Secret=}"
        secret="${secret%%,*}"
        container_secrets+="${secret}"$'\n'
        grep -qxF "$secret" <<< "$podman_secrets" ||
          fail "Missing $secret in sync-secrets PODMAN_SECRETS"
      fi
    done < "$container"
  done

  for unit in "$SYSTEMD_DIR"/*.service; do
    [ -e "$unit" ] || continue
    unit_base=$(basename "$unit")
    while IFS= read -r raw_line; do
      line="${raw_line#"${raw_line%%[![:space:]]*}"}"
      if [[ "$line" == LoadCredential=* ]]; then
        cred="${line#LoadCredential=}"
        cred="${cred%%:*}"
        if [[ "$unit_base" == *@.service && "$cred" == *%i* ]]; then
          prefix="${unit_base%.service}"
          instances=$(grep -oE "${prefix}[[:alnum:]_.-]+\.(timer|service)" "$REPO_ROOT/Containerfile" | sed -E "s#^${prefix}##; s#\.(timer|service)\$##" | sort -u || true)
          [ -n "$instances" ] || fail "No enabled instances in Containerfile for $unit_base"
          while IFS= read -r instance; do
            [ -n "$instance" ] || continue
            resolved="${cred//%i/$instance}"
            unit_creds+="${resolved}"$'\n'
            grep -qxF "$resolved" <<< "$host_creds" ||
              fail "Missing $resolved in sync-secrets HOST_CREDENTIALS"
          done <<< "$instances"
        else
          unit_creds+="${cred}"$'\n'
          grep -qxF "$cred" <<< "$host_creds" ||
            fail "Missing $cred in sync-secrets HOST_CREDENTIALS"
        fi
      fi
    done < "$unit"
  done

  while IFS= read -r key; do
    [ -n "$key" ] || continue
    grep -qxF "$key" <<< "$container_secrets" ||
      fail "Unused $key in sync-secrets PODMAN_SECRETS"
    key="$key" yq -e 'has(strenv(key))' "$HOMELAB_DIR/secrets.sops.yaml" >/dev/null ||
      fail "Missing SOPS key $key in secrets.sops.yaml"
  done <<< "$podman_secrets"

  while IFS= read -r key; do
    [ -n "$key" ] || continue
    grep -qxF "$key" <<< "$unit_creds" ||
      fail "Unused $key in sync-secrets HOST_CREDENTIALS"
    key="$key" yq -e 'has(strenv(key))' "$HOMELAB_DIR/secrets.sops.yaml" >/dev/null ||
      fail "Missing SOPS key $key in secrets.sops.yaml"
  done <<< "$host_creds"

  sops_keys=$(yq -r 'keys | .[] | select(. != "sops")' "$HOMELAB_DIR/secrets.sops.yaml")
  while IFS= read -r key; do
    [ -n "$key" ] || continue
    grep -qxF "$key" <<< "${podman_secrets}"$'\n'"${host_creds}" ||
      fail "Unused SOPS key $key in secrets.sops.yaml"
  done <<< "$sops_keys"

  echo "test_secrets_match_sync_script ... ok"
}

test_runner_ids_consistent() {
  local sysusers="$MASHU_ROOT/usr/lib/sysusers.d/forgejo-runner.conf"
  local slice_dropin="$SYSTEMD_DIR/user-5009.slice.d/10-ci-limits.conf"
  local volume="$QUADLET_DIR/forgejo-runner-data.volume"
  local container="$QUADLET_DIR/forgejo-runner.container"
  local config="$HOMELAB_DIR/forgejo-runner/config.json"
  local falco_container="$QUADLET_DIR/falco.container"
  local falco_plugins="$HOMELAB_DIR/falco/plugins.yaml"

  assert_contains "$sysusers" "g forgejo-runner 5012"
  assert_contains "$sysusers" "u runner-engine 5009:5012"
  assert_file "$slice_dropin" "Missing $slice_dropin"
  assert_contains "$volume" "User=5009"
  assert_contains "$volume" "Group=5012"
  assert_contains "$container" "User=5009:5012"
  assert_contains "$container" "/run/user/5009/podman/podman.sock"
  assert_contains "$container" "Slice=user-5009.slice"
  assert_contains "$config" "/run/user/5009/podman/podman.sock"
  assert_contains "$falco_container" "/run/user/5009/podman"
  assert_contains "$falco_container" "GroupAdd=5012"
  assert_contains "$falco_plugins" "/run/user/5009/podman/podman.sock"

  echo "test_runner_ids_consistent ... ok"
}

test_homelab_configs_parse
test_quadlet_references_exist
test_secrets_match_sync_script
test_runner_ids_consistent
