# kde-lid-layout-guard

Keeps the internal laptop panel off whenever the lid is closed, on KDE Plasma 6 (Wayland), by repairing the display layout after KWin applies it.

## The problem it solves

KWin 6.8 keeps display layouts *per lid state*. `~/.config/kwinoutputconfig.json` holds two named blocks — `outputs` (per-connector settings) and `setups` (saved layouts) — and every setup carries a `lidClosed` flag. Closing the lid makes KWin switch to the `lidClosed: true` variant of the currently connected monitor combination.

Two things go wrong there:

1. **KWin only rewrites the variant matching the current lid state.** Configure the screens with the lid open and only the `lidClosed: false` setup is updated; the `lidClosed: true` one stays as it was when it was created.
2. **Layouts KWin generates for a new monitor combination can enable the internal panel and give it `priority 1`** (primary). Closing the lid then extends the desktop onto a dead screen and puts the Display settings window on it.

Because each distinct set of connected outputs has its own pair of setups, fixing the stored entries does not generalise: a new desk setup with different monitors produces a new pair. This guard enforces the invariant at runtime instead.

## The invariant

> Lid closed and at least one external output active ⇒ **no internal panel enabled**, and **exactly one external holds `priority 1`** (primary).

If no external output is active, the guard does nothing: disabling the panel would leave the session with zero outputs.

## How it works

- Polls `/proc/acpi/button/lid/*/state` once a second (a file read; no D-Bus traffic).
- Acts on an open→closed transition, and once at startup if the lid is already shut. Waits `SETTLE_SECONDS` (2 s) so KWin finishes applying its own layout first.
- Reads live state via `kscreen-doctor -j`, and only writes when the invariant is violated. In steady state it is one read-only call per check.
- Applies the repair as a single atomic `kscreen-doctor` call: disable internal panels, give one external `priority 1`, demote any duplicate primaries to 2.
- Re-checks the lid before **every** attempt: if the lid was reopened, the repair is abandoned so the panel is never left dark. (The guard can only disable an output, never re-enable it.)
- While the lid stays closed it re-checks every `POLL_CLOSED_SECONDS` (15 s), because plugging a monitor in with the lid shut makes KWin generate a new lid-closed setup with no lid event at all.
- Verifies the result and retries up to `MAX_ATTEMPTS` (4) if KWin has not settled.
- Internal panels are identified by connector name prefix: `eDP*`, `LVDS*`.

Deliberate non-actions:

- Never edits `kwinoutputconfig.json` — KWin rewrites it from memory and the edit would be lost. All changes go through `kscreen-doctor`.
- Never rewrites output `position`. Priority alone decides the primary, and positions are persisted into the saved setup, so moving outputs would change the user's layout for no functional gain.

## Requirements

- KDE Plasma 6 / KWin 6 (Wayland), Fedora 45 tested.
- `kscreen-doctor` (package `kscreen`).
- Python 3, standard library only.
- An ACPI lid switch. If none is found the guard logs an error and does nothing rather than assuming the lid is open.

## Install

```bash
./install.sh              # copies the files, reloads systemd, enables and starts it
./install.sh --dry-run    # show what it would do, change nothing
```

It refuses to run as root (the unit lives in your user manager), checks for `kscreen-doctor`, and is safe to re-run.

Manual equivalent, if you prefer:

```bash
install -m 0755 kde-lid-layout-guard.py ~/.local/bin/
mkdir -p ~/.config/systemd/user
cp kde-lid-layout-guard.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now kde-lid-layout-guard.service
```

Logs go to the journal:

```bash
journalctl --user -u kde-lid-layout-guard -f
```

Uninstall:

```bash
./uninstall.sh              # stops and disables the service, removes the installed files
./uninstall.sh --dry-run    # show what it would do, change nothing
```

`uninstall.sh` leaves the repository alone and never edits `kwinoutputconfig.json`; the display layout stays as it is at the moment you run it.

## Usage without the service

```bash
./kde-lid-layout-guard.py --once --dry-run   # report only, change nothing
./kde-lid-layout-guard.py --once             # check and repair now
./kde-lid-layout-guard.py                    # watch the lid (foreground)
```

`--dry-run` requires `--once`.

## Tests

```bash
python3 -m unittest -v test_kde_lid_layout_guard.py
```

Six tests over the pure logic (`violations()`, `plan()`, `verify()`) using stored layouts copied from a real `kwinoutputconfig.json`, plus one mocked test for the lid-reopen safety check. That safety test was mutation-checked: deleting the check from a throwaway copy makes it fail.

## Known limits

- Suspend/resume is not handled explicitly; the ACPI switch keeps reporting state and the guard resumes on its next tick.
- Cannot re-enable the internal panel. If a repair lands while the lid is open (should not happen — the lid is re-checked before each attempt), the panel stays off until the next lid open→closed cycle or a manual fix.
- `eDP*`/`LVDS*` is a connector-name heuristic. An external panel that enumerates with one of those prefixes would be treated as internal.
- It repairs after KWin acts, so a wrong layout can be visible for about 2 s before it is corrected. Accepted trade-off.
- Does not try to pre-clean the stored `lidClosed` setups for monitor combinations that are currently unplugged; those are corrected the first time they are used.

## Files

| File | Purpose |
|---|---|
| `kde-lid-layout-guard.py` | The guard |
| `kde-lid-layout-guard.service` | systemd user unit (`graphical-session.target`, ordered after `plasma-kwin_wayland.service`, `Restart=always`) |
| `test_kde_lid_layout_guard.py` | Unit tests for the layout logic |
| `install.sh` | Installs the script and unit into `~/.local/bin` and `~/.config/systemd/user`, enables and starts the service |
| `uninstall.sh` | Stops and disables the service, removes the installed files |
