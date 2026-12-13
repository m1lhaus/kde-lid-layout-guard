#!/usr/bin/env bash
# Remove the KDE lid layout guard service and the files install.sh placed.
# Leaves the repository untouched and never edits kwinoutputconfig.json.

set -euo pipefail

DRY=0
for arg in "$@"; do
    case "$arg" in
        -n|--dry-run) DRY=1 ;;
        -h|--help) echo "usage: $0 [--dry-run]"; exit 0 ;;
        *) echo "unknown option: $arg" >&2; exit 2 ;;
    esac
done

run() {
    echo "+ $*"
    [[ $DRY -eq 1 ]] && return 0
    "$@"
}

BIN="$HOME/.local/bin/kde-lid-layout-guard.py"
UNIT="$HOME/.config/systemd/user/kde-lid-layout-guard.service"
UNIT_NAME="kde-lid-layout-guard.service"

if [[ $EUID -eq 0 ]]; then
    echo "error: run this as your normal user, not root" >&2
    exit 1
fi

# Ignore failures here: the unit may already be stopped or never enabled.
run systemctl --user disable --now "$UNIT_NAME" || true
if [[ -f "$UNIT" ]]; then run rm -f "$UNIT"; fi
if [[ -f "$BIN" ]]; then run rm -f "$BIN"; fi
run systemctl --user daemon-reload
run systemctl --user reset-failed "$UNIT_NAME" || true

if [[ $DRY -eq 1 ]]; then
    echo
    echo "dry run: nothing was changed"
    exit 0
fi

echo "removed. the display layout stays as it is now."
