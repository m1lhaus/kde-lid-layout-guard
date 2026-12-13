#!/usr/bin/env bash
# Install the KDE lid layout guard as a systemd user service.
# Run as your normal user, from the repository directory.

set -euo pipefail

DRY=0
for arg in "$@"; do
    case "$arg" in
        -n|--dry-run) DRY=1 ;;
        -h|--help) echo "usage: $0 [--dry-run]"; exit 0 ;;
        *) echo "unknown option: $arg" >&2; exit 2 ;;
    esac
done

die() { echo "error: $*" >&2; exit 1; }

run() {
    echo "+ $*"
    [[ $DRY -eq 1 ]] && return 0
    "$@"
}

SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT_SRC="$SRC_DIR/kde-lid-layout-guard.py"
UNIT_SRC="$SRC_DIR/kde-lid-layout-guard.service"
BIN_DIR="$HOME/.local/bin"
UNIT_DIR="$HOME/.config/systemd/user"
UNIT_NAME="kde-lid-layout-guard.service"

if [[ $EUID -eq 0 ]]; then
    die "run this as your normal user, not root (systemd --user needs your session)"
fi
[[ -f "$SCRIPT_SRC" ]] || die "missing $SCRIPT_SRC"
[[ -f "$UNIT_SRC" ]] || die "missing $UNIT_SRC"
command -v systemctl >/dev/null || die "systemctl not found"
command -v kscreen-doctor >/dev/null || die "kscreen-doctor not found (package: kscreen)"

if [[ ! -d "$BIN_DIR" ]]; then run mkdir -p "$BIN_DIR"; fi
if [[ ! -d "$UNIT_DIR" ]]; then run mkdir -p "$UNIT_DIR"; fi

run install -m 0755 "$SCRIPT_SRC" "$BIN_DIR/kde-lid-layout-guard.py"
run install -m 0644 "$UNIT_SRC" "$UNIT_DIR/$UNIT_NAME"
run systemctl --user daemon-reload
run systemctl --user enable "$UNIT_NAME"
run systemctl --user restart "$UNIT_NAME"

if [[ $DRY -eq 1 ]]; then
    echo
    echo "dry run: nothing was changed"
    exit 0
fi

echo
systemctl --user --no-pager status "$UNIT_NAME" | head -5 || true
echo
echo "installed. logs: journalctl --user -u kde-lid-layout-guard -f"
