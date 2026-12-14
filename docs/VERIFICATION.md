# Pampi verification log

> Historical verification record: gameplay and workspace scene commands
> below describe older builds. The current candidates no longer expose them.

## 2026-12-13, later check — Ubuntu candidate `022a3bb`

The frozen binary in `dist/ubuntu-preview-022a3bb/bundle/Pampi/Pampi`
ran on Ubuntu 24.04.5 x86_64 using native Wayland. The standard launch
included the `coding_pet` and `rest_already_tucked` art without a draft
flag; menu controls changed size and restored the window. Standard game
preview loaded directional art and the workspace simulator opened as a
separate scene. These launch checks did not change real workspaces or
enable GNOME extensions.

All 180 source tests passed before freezing. The archive passed temporary
install, launch and uninstall while preserving preferences. The archive
and separate GNOME 46 add-on both matched their SHA-256 files. Scope
limits from the earlier candidate still apply, except that opt-in click
routing was confirmed separately in nested Weston below and both work
adapters passed separate isolated live-client probes (see
[work signals](WORK_SIGNALS.md)).

## 2026-12-13 — Ubuntu control candidate `37fee71`

On Ubuntu 24.04.5 x86_64, 171 Python tests passed before freezing.
The archive was extracted and the workspace simulator launched offscreen.
The installer was then tested in a temporary XDG path containing spaces and
Cyrillic, with no system Python on PATH for launch; uninstall left preferences
intact. No installation was made into the normal profile.

On the running Wayland session the frozen executable passed:

- `--game-preview --smoke --expect-qpa wayland`: both directional clips loaded
  without `--draft-art`; source sprite 256 × 256.
- `--smoke-controls --expect-qpa wayland`: changed size to 128, hid and
  restored via the tray menu action with temporary preferences.
- `--probe-wayland-silhouette --smoke --expect-qpa wayland`: opt-in
  silhouette launched. This did not test real pointer click-through,
  compositor movement or input focus in another application.

The GNOME 46 sidecar ZIP, separate VS Code VSIX and Chromium test archive all
matched their recorded SHA-256 digests. The GNOME add-on was not enabled
during this check. See [GNOME integration](GNOME_WORKSPACES.md) and
[work signals](WORK_SIGNALS.md) for what those adapters do. A digest check
does not establish that the add-ons work in the user's normal session.

The previous public test commit `82e6bbe` passed [CI run 49109404997](https://github.com/Maksggs/pampi-desktop-pet/actions/runs/49109404997)
for Ubuntu x64, Windows x64 and macOS arm64. That is not native interactive
acceptance, and the later changes above are not covered by that run.

Before publishing:

- Confirm project/art distribution rights and the project license, and
  complete notices for bundled dependencies on each target.
- Validate the exact release archives in ordinary clean Windows/macOS
  sessions: install/app launch, resize/DPI, focus, tray or restoration,
  uninstall as applicable, and signature/notarization requirements.
- Keep optional features unpublished or explicitly experimental until their
  own checks pass: GNOME follow/pin in real workspaces, physical clicks across
  transparent edges and Chrome-to-Pampi activity in a supported live field.
- Review remaining draft/reused poses in motion before calling the full
  animation plan complete. Retain the single shared ≤16 RGBA palette,
  transparency and 256 × 256 per source frame.

The following entries describe earlier snapshots; the candidate status
above supersedes their older feature-availability statements.


The release matrix starts as **not run**. A launch smoke test does not verify how
the real desktop dispatches mouse events, focuses windows or handles workspaces.

| Host | Verified | Not yet verified |
|---|---|---|
| Home Ubuntu 24.04.5, native Wayland | Qt 6.8.3 compact window starts, renders one 192 px frame from the 256 px reference, and exits successfully. | Real pointer pass-through, editor focus and compositor placement (T01–T04). |
| Qt offscreen | Prototype rendered; 3 automated tests cover alpha-region math, mode selection and simulated sprite hit-testing. | Actual compositor behavior. |
| Windows 11 / macOS | Not run. | Package and interactive desktop tests. |

P0 preflight commands from the repository root:

    uv venv --python /usr/bin/python3 .venv
    uv pip install --python .venv/bin/python 'PySide6-Essentials==6.8.3'
    QT_QPA_PLATFORM=offscreen PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v
    PYTHONPATH=src .venv/bin/python -m pampi --smoke

The default is a compact window. The explicitly selected overlay probe is not a
claim that the underlying platform safely routes all pointer events.

## Integration checkpoint

- 16 tests pass on the Ubuntu development host; the same tests pass after installing the project as a package.
- Both source and frozen Linux candidate start on native Wayland. The Qt offscreen smoke test also passed for the frozen executable.
- The frozen bundle is a local verification artifact, not a clean-system install test and not a release. X11 was not verified; this host is missing libxcb-cursor.so.0 for the xcb plugin.
- The CI workflow describes three candidates; it has not yet run remotely. The workflow publishes temporary CI artifacts only, not GitHub Releases.
- The approved 256×256 reference is the only authored asset in the manifest at this point. Logical blink/sleep/petting behavior is tested; their additional artwork is not yet implemented. The loader rejects source frames larger/smaller than 256×256 and colors outside the common 16-RGBA reference palette.

Art studies: `--draft-art` enables nine provisional pose exports, all
256×256 RGBA and checked against the exact shared reference palette.
These are pose studies with reused frames, not a finished production sheet.
Compare the original silhouette and shared paw support at the real scale before
promoting them to default clips. The normal mode still uses the approved reference.

## P2 model: R14 and R16 (partial)

- The Qt-free movement model bounds the paw reference point, turns or sits at
  the next alternating support boundary, and finishes a sitting transition
  before restarting. No artwork is mirrored or repositioned by the model.
- The item model uses stable IDs, lifetimes, one-time placement events,
  desk-scoped interactions and independent note/fox actions. Cancelling
  before placement removes the carried item; a landed item stays until
  dismissed or expired. No real desktop workspace adapter is implied.
- 25 tests passed on Ubuntu. The new models are not wired into the window.
  Animated paw alignment, trotting, drag and real desktop interaction remain
  open; no visual acceptance is claimed.

R17 (model only): tests cover cancellation before and at take-off, landing
with quiet mode enabled in flight, and the play/typing guards. The jump does
not read or move the system cursor and is not exposed by the window yet.

## Gameplay preview

Run `PYTHONPATH=src .venv/bin/python -m pampi --game-preview` from the checkout.
This separate fixed-size window lets a click set the walking target, and has
buttons for a jump, cancellation, note, toy and quiet mode. A click on a
deposited note does not also set a walking target. No OS cursor movement,
global input hooks, compositor positioning or persistent preferences are used.
The normal mode is unchanged. The preview uses the approved static sprite and
synthetic in-window displacement to inspect timing, not final directional
art or visual paw alignment. There is no real workspace integration.

35 tests passed on Ubuntu, including event precedence and Qt click routing.
The normal window and preview both rendered and exited in native Wayland smoke
tests. Manual desktop acceptance, Windows and macOS are still open.

R15 (preview only): a left press on a visible sprite pixel can become a click,
a fixed hold at 300 ms, or a drag on motion strictly beyond 8 logical px before
that timeout. The choice is latched. Drag retains its grab offset and stays
within the scene; release, loss of implicit Qt grab, or deactivation starts
one 5 × 90 ms landing. It does not emit a click on release. No global pointer
grab or system positioning is used. Static artwork still stands in for
interaction frames. 40 tests passed; both Wayland smoke tests rendered.

R07 (atlas import preparation): all 47 planned tags are recognized by the
PNG+JSON validator. The approved reference made a round trip through local
Aseprite 1.3.18.6-dev and preserved its exact RGBA values. See
[ATLAS.md](ATLAS.md) for export and coordinate conventions. 46 tests passed.
A validated one-frame fixture does not fulfill R09's production artwork.

## Virtual desktop policy

R18/R19 (model only): with an injected confirmed workspace ID, a desktop
change blocks hits immediately and settles only after 250 ms without a new
candidate and after an optional compositor transition/overview has ended.
The policy selects one arrival reaction, preserves the sleep state supplied
by the host, waits for the current body action to settle, and falls back
to ordinary visibility if the source disappears. Rapid A→B→C, cancelled
swipe, pinned sleep, input lock through peek, and deleted home are covered
by tests. This is not a native adapter; the ordinary window is unchanged.

Use `PYTHONPATH=src .venv/bin/python -m pampi --workspace-preview` for the
A/B/C simulator. It changes no real workspace. The simulator preserves
desk-owned notes, ignores clicks during a transition and completes a jump
or drag landing before showing the new desk. Sleep and arrival graphics are
represented by state labels, not clean animation. 54 tests passed and the
normal, game preview and workspace preview windows started on native Wayland.

GNOME Shell 46.0 on the Ubuntu development host: read-only session-bus
introspection of `org.gnome.Shell` exposed `OverviewActive`, not a confirmed
active workspace ID. [Mutter lists signals on Meta.WorkspaceManager](https://mutter.gnome.org/meta/class.WorkspaceManager.html),
which [GNOME Shell extensions can access](https://gjs.guide/extensions/overview/architecture.html).
No extension was installed or enabled and no native signal adapter has
passed acceptance. Keep these functions off in the normal app.

## Fast Ubuntu preview gate

Build locally with `bash packaging/ubuntu_preview.sh`. On this Ubuntu 24.04.5
x86-64 host, source e348f64 passed all 54 tests. The standalone archived
binary, extracted outside the source checkout, rendered the basic window,
draft art and workspace simulator on native Wayland with no Python command
on its PATH. This is a local preview; the artifact is not a public release.
Do not require multi-monitor, overlay, real desktop transitions or optional
integrations to make this compact preview available. Keep unit/palette tests
and smoke tests. Gate any public OS-specific release on clean installation,
startup, focus, clicks, uninstall where applicable, and signature where
required. Unsupported or unfinished optional features remain off.

## First base animation: blink

The default bank now uses an aligned three-frame blink (70 ms per frame).
Only the two eye regions differ from idle: the accepted silhouette, nose,
mouth, ears, body, paws and tail remain pixel-identical. Aligned eyelids
were reviewed next to the base art and use its exact shared RGBA palette.
The other visual studies are still behind `--draft-art`.

## Short response to a head click

The base window now holds a distinct closed-eye expression after a head
click; cheek pixels return to idle when the five-frame reaction ends.
This is the compact response, not the full planned head-tilt and holding
animation. The ears, paws and tail remain unmodified. Only the approved
palette is used; draft sleep and other full-body poses remain opt-in.

## Compact seated sleep

The normal build now shows eyes closing, a settled seated sleep pose and
eyes reopening rather than displaying open eyes in an unwritten sleep clip.
The logical sleep timer and its short/long wake branches are unchanged.
Both use seated frames in the compact art set. This does not ship the
full curled sleep, breathing animation or the planned full-body stretch;
those studies remain behind `--draft-art`. The two art sets are validated
against the same palette and may define distinct frames for a common tag.

The Ubuntu preview archive includes an optional user-only installer. The
fast package check extracts and installs the binary into an isolated XDG
path with spaces and Cyrillic, launches it, removes app and launcher, and
verifies that configuration is retained. The normal home directory is not
modified. See [Ubuntu preview instructions](UBUNTU_PREVIEW.md).

## Local work event contract

P3.B, transport-independent: tests verify separate browser/editor opt-in,
focus handover, blur, inactivity timeout and sleep preservation. The only
message field is `event` (activity/pause/blur); the adapter supplies source
identity out of band. There is no global hook, server, listener or real
VS Code/browser adapter in this stage. No input text or metadata is accepted.

Use `PYTHONPATH=src .venv/bin/python -m pampi --work-preview`. Both simulated
sources start off. The browser cue plays once and holds its final pose;
the editor loop finishes its nearest paw contact before yielding, and sleep
takes precedence over input. The preview shows the clip name and frame
index; missing work artwork still uses the reference, not a purported
finished animation. No live typing is observed.

For a real adapter, bind named sources independently of message bodies.
The VS Code extension should publish only editor-change/focus state with no
document identifiers or change payloads. A browser native messaging host
should be restricted to the approved extension ID and explicitly supported
page fields. Prefer a current-user-only endpoint with bounded messages and
no TCP listener; keep adapters disabled until accepted in their real clients.

P3.B infrastructure now has a tested user-only `QLocalServer` receiver
for future adapters, with per-endpoint source identity, a 64-byte maximum
body, timeout, and a lock preventing two app instances replacing the same
endpoint. It is not started by the normal app or simulator. Adapter
registration and live client compatibility have not been tested.

## 2026-12-13 — click-through in nested Weston

On Ubuntu x86_64, Weston 13.0.0 (desktop shell, X11 backend and Pixman)
ran inside a fresh Xvfb, with its own X cookie and Wayland runtime.
Both fixture windows used Qt's native `wayland` backend. At scale 1, an
XTEST click routed through Weston to the green window behind a transparent
corner. After remapping the upper fixture, a click on the visible head
reached Pampi only. No Qt mouse events were injected directly.

Run `bash packaging/probes/wayland_input.sh` with Weston ≥13, Xvfb, xauth,
libXtst and the project venv. The probe supports
`PAMPI_WESTON_EXECUTABLE` and `PAMPI_WESTON_SHELL_CLIENT` when testing a
locally extracted Weston. For the extracted Ubuntu 13 package, expose
Weston's library directories and point `WESTON_MODULE_MAP` to the extracted
X11 backend and desktop shell. The probe creates and deletes its own
runtime; it never uses the real desktop for input.

This checks the two click routes in Weston, not GNOME/Mutter, other
compositors, fractional Wayland scaling, focus stealing or always-on-top
behavior. It does not activate the experimental mode by default.
