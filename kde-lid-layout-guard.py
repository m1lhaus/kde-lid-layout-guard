#!/usr/bin/env python3
"""Keep the internal laptop panel off whenever the lid is closed.

Invariant: if the lid is closed and at least one external output is active, every
internal panel output is disabled and exactly one external holds priority 1
(primary). The guard runs *after* KWin applies its own saved or freshly generated
layout, so stale and brand-new lidClosed setups are repaired alike.

Read-only unless the layout violates the invariant. Never edits
kwinoutputconfig.json and never moves an output that does not need to move.
"""

import argparse
import json
import pathlib
import subprocess
import sys
import time

PANEL_PREFIXES = ("eDP", "LVDS")  # internal connectors
SETTLE_SECONDS = 2.0              # let KWin apply its own config first
MAX_ATTEMPTS = 4
POLL_CLOSED_SECONDS = 15.0        # re-check for monitor changes while the lid stays shut
TICK_SECONDS = 1.0


def log(msg):
    print(f"lid-layout-guard: {msg}", flush=True)


def lid_closed():
    """True/False from the ACPI lid switch. Raises rather than guess."""
    paths = list(pathlib.Path("/proc/acpi/button/lid").glob("*/state"))
    if not paths:
        raise RuntimeError("no ACPI lid switch found; refusing to guess lid state")
    for path in paths:
        try:
            return "closed" in path.read_text()
        except OSError as exc:
            raise RuntimeError(f"cannot read {path}: {exc}") from exc


def read_outputs():
    proc = subprocess.run(["kscreen-doctor", "-j"], capture_output=True,
                          text=True, timeout=20)
    if proc.returncode != 0 or not proc.stdout.strip():
        raise RuntimeError(
            f"kscreen-doctor -j failed rc={proc.returncode}: {proc.stderr.strip()[:200]}")
    return json.loads(proc.stdout)["outputs"]


def is_panel(name):
    return name.startswith(PANEL_PREFIXES)


def violations(outs):
    """Everything wrong with this layout. Empty list = invariant holds.

    The single source of truth for both plan() and verify().
    """
    live = [o for o in outs if o.get("connected") and o.get("enabled")]
    externals = [o for o in live if not is_panel(o["name"])]
    if not externals:
        # Nothing to switch to; disabling the panel would leave zero outputs.
        return []
    found = []
    panels = [o["name"] for o in live if is_panel(o["name"])]
    if panels:
        found.append(f"panel enabled: {panels}")
    primaries = [o["name"] for o in externals if o.get("priority") == 1]
    if len(primaries) != 1:
        found.append(f"expected exactly one primary, got {len(primaries)}: {primaries}")
    return found


def plan(outs):
    """kscreen-doctor arguments that repair the layout, or [] when it is fine."""
    found = violations(outs)
    if not found:
        return [], "layout ok"

    live = [o for o in outs if o.get("connected") and o.get("enabled")]
    args = [f"output.{o['name']}.disable" for o in live if is_panel(o["name"])]

    externals = [o for o in live if not is_panel(o["name"])]
    primaries = [o for o in externals if o.get("priority") == 1]
    if len(primaries) != 1:
        keep = min(externals, key=lambda o: o["pos"]["x"])
        for out in externals:
            if out is not keep and out.get("priority") == 1:
                args.append(f"output.{out['name']}.priority.2")
        args.append(f"output.{keep['name']}.priority.1")

    return args, "; ".join(found)


def verify(outs):
    found = violations(outs)
    return not found, "; ".join(found) if found else "ok"


def enforce(dry_run=False, quiet=False):
    """Repair the current layout. Never acts unless the lid is closed."""
    if not lid_closed():
        if not quiet:
            log("lid open; leaving the layout alone")
        return True

    args, reason = plan(read_outputs())
    if not args:
        if not quiet:
            log(f"ok: {reason}")
        return True

    log(f"repairing [{reason}] -> kscreen-doctor {' '.join(args)}")
    if dry_run:
        return True

    for attempt in range(1, MAX_ATTEMPTS + 1):
        if not lid_closed():
            log("lid reopened mid-repair; stopping so the panel is not left dark")
            return True
        proc = subprocess.run(["kscreen-doctor", *args], capture_output=True,
                              text=True, timeout=30)
        if proc.returncode != 0:
            log(f"kscreen-doctor failed rc={proc.returncode}: {proc.stderr.strip()[:200]}")
            return False
        ok, detail = verify(read_outputs())
        if ok:
            log(f"verified on attempt {attempt}: {detail}")
            return True
        log(f"attempt {attempt} not settled: {detail}")
        time.sleep(1.0)
    return False


def watch():
    prev = None
    next_check = 0.0
    while True:
        try:
            closed = lid_closed()
            if closed and prev is not True:
                log("lid closed")
                time.sleep(SETTLE_SECONDS)
                enforce()
                next_check = time.monotonic() + POLL_CLOSED_SECONDS
            elif closed and time.monotonic() >= next_check:
                enforce(quiet=True)  # catches a monitor plugged in while shut
                next_check = time.monotonic() + POLL_CLOSED_SECONDS
            prev = closed
        except Exception as exc:
            log(f"error: {exc}")
            prev = None
            time.sleep(5.0)
        time.sleep(TICK_SECONDS)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true", help="check/enforce now and exit")
    ap.add_argument("--dry-run", action="store_true", help="report, change nothing")
    ns = ap.parse_args()
    if ns.once:
        sys.exit(0 if enforce(dry_run=ns.dry_run) else 1)
    if ns.dry_run:
        ap.error("--dry-run needs --once")
    try:
        watch()
    except KeyboardInterrupt:
        pass
