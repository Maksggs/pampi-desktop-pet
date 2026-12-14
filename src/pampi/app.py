"""Pampi baseline runtime; smoke mode never touches the user's preferences."""
import argparse
import json
import os
from pathlib import Path
import sys

from PySide6.QtCore import QStandardPaths, QTimer
from PySide6.QtGui import QRegion
from PySide6.QtWidgets import QApplication

from .animation import SpriteBank
from .controller import Controller
from .instance import Instance
from .platforms import window_mode
from .ui_qt import PetWindow


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pampi desktop pet")
    parser.add_argument("--game-preview", action="store_true", help="Open the isolated game preview")
    parser.add_argument("--workspace-preview", action="store_true", help="Simulate desks A/B/C locally")
    parser.add_argument("--work-preview", action="store_true", help="Simulate browser/editor events locally")
    parser.add_argument("--editor-events", action="store_true", help="Enable Linux editor IPC in work preview")
    parser.add_argument("--browser-events", action="store_true", help="Enable Linux Chromium IPC in work preview")
    parser.add_argument("--gnome-workspace-preview", action="store_true", help="Read optional GNOME workspace source")
    parser.add_argument("--gnome-compact", action="store_true",
                        help="Use the optional read-only GNOME source for the ordinary pet window")
    window_probes = parser.add_mutually_exclusive_group()
    window_probes.add_argument("--probe-overlay", action="store_true", help="Opt in to a local window experiment")
    window_probes.add_argument("--probe-wayland-silhouette", action="store_true",
                               help="Try a transparent compact window on native Wayland")
    parser.add_argument("--draft-art", action="store_true", help="Opt in to provisional sprite studies")
    parser.add_argument("--smoke", action="store_true", help="Render one frame and exit")
    parser.add_argument("--smoke-controls", action="store_true", help="Check menu controls with temporary preferences")
    parser.add_argument("--expect-qpa", help="Require a specific Qt backend in smoke mode")
    parser.add_argument("--preview-atlas", nargs=2, type=Path, metavar=("PNG", "JSON"),
                        help="Load an authored atlas in a game or workspace preview only")
    args = parser.parse_args(argv)
    if args.gnome_compact and (not sys.platform.startswith("linux") or args.smoke or args.smoke_controls
                               or args.game_preview or args.workspace_preview or args.work_preview
                               or args.editor_events or args.browser_events or args.gnome_workspace_preview):
        parser.error("--gnome-compact requires the normal Linux pet window")
    if args.expect_qpa and not (args.smoke or args.smoke_controls):
        parser.error("--expect-qpa requires --smoke or --smoke-controls")
    if args.smoke_controls and (args.smoke or args.game_preview or args.workspace_preview
                                or args.gnome_workspace_preview or args.work_preview
                                or args.editor_events or args.browser_events or args.probe_overlay):
        parser.error("--smoke-controls checks only the normal compact window")
    if args.preview_atlas and (not (args.game_preview or args.workspace_preview or args.gnome_workspace_preview)
                               or args.work_preview or args.editor_events or args.browser_events):
        parser.error("--preview-atlas requires a game or workspace preview")
    app = QApplication([sys.argv[0]])
    app.setApplicationName("Pampi")
    app.setOrganizationName("Pampi")
    qpa = app.platformName()
    if args.expect_qpa and qpa != args.expect_qpa:
        print(f"Expected Qt backend {args.expect_qpa}; loaded {qpa}", file=sys.stderr)
        return 2
    mode = window_mode(qpa, probe=args.probe_overlay, silhouette=args.probe_wayland_silhouette)
    if args.probe_wayland_silhouette and not mode.silhouette:
        print("The silhouette probe requires the native Wayland Qt backend.", file=sys.stderr)
        return 2

    def verify_render(widget, image):
        if image.isNull():
            return 1
        if args.expect_qpa:
            handle = widget.windowHandle()
            if handle is None or not handle.isExposed():
                print("Smoke window did not become exposed.", file=sys.stderr)
                return 1
        return 0

    bank = SpriteBank.load(drafts=args.draft_art)
    if args.smoke_controls:
        from tempfile import TemporaryDirectory
        from .control_probe import check_controls

        with TemporaryDirectory(prefix="Pampi controls ") as scratch:
            ctrl = Controller(app, bank, mode, Path(scratch) / "settings.json")

            def finish_controls():
                try:
                    result = check_controls(ctrl, verify_render)
                except Exception as exc:
                    print(f"Pampi control check: {exc}", file=sys.stderr)
                    app.exit(1)
                else:
                    print(json.dumps({"qpa": qpa, **result}))
                    app.exit(0)

            QTimer.singleShot(100, finish_controls)
            return app.exec()

    if (args.game_preview or args.workspace_preview or args.gnome_workspace_preview
            or args.work_preview or args.editor_events or args.browser_events):
        if args.work_preview or args.editor_events or args.browser_events:
            from .work_preview import WorkPreview

            try:
                preview = WorkPreview(bank, editor_events=args.editor_events, browser_events=args.browser_events)
            except (OSError, ValueError, RuntimeError) as exc:
                print(f"Pampi work preview: {exc}", file=sys.stderr)
                return 2
        else:
            from .game_preview import Preview

            try:
                atlas = None
                if args.preview_atlas:
                    from PySide6.QtGui import QImage
                    from .atlas import validate_atlas

                    png, manifest = args.preview_atlas
                    atlas = validate_atlas(QImage(str(png), "PNG"), json.loads(manifest.read_text(encoding="utf-8")),
                                           bank.reference)
                preview = Preview(bank, atlas=atlas, bundled_art=args.game_preview or args.draft_art,
                                  simulate_workspaces=args.workspace_preview and not args.gnome_workspace_preview,
                                  gnome_workspaces=args.gnome_workspace_preview)
            except (OSError, ValueError) as exc:
                print(f"Pampi preview atlas: {exc}", file=sys.stderr)
                return 2
            except ImportError:
                print("GNOME workspace preview requires QtDBus; ordinary Pampi remains available.", file=sys.stderr)
                return 2
        preview.show()
        if args.smoke:
            def finish_preview():
                result = {}
                if args.game_preview and not (args.workspace_preview or args.gnome_workspace_preview
                                              or args.work_preview or args.editor_events or args.browser_events):
                    from .game_probe import check_game_items
                    try:
                        result = check_game_items(preview)
                    except (RuntimeError, ValueError) as exc:
                        print(f"Pampi game check: {exc}", file=sys.stderr)
                        app.exit(1)
                        return
                image = preview.grab().toImage()
                print(json.dumps({"qpa": qpa, "preview": True, **result,
                                  "sprite": [bank.reference.width(), bank.reference.height()],
                                  "rendered": [image.width(), image.height()],
                                  "directional_art": (preview.stage.art.atlas is not None
                                                      if hasattr(preview, "stage") else None)}))
                app.exit(verify_render(preview, image))
            QTimer.singleShot(100, finish_preview)
        return app.exec()

    if args.smoke:
        window = PetWindow(bank.reference, mode)
        window.show()

        def finish():
            img = window.grab().toImage()
            print(json.dumps({"qpa": qpa, "session": os.environ.get("XDG_SESSION_TYPE"),
                              "mode": mode.label, "sprite": [bank.reference.width(), bank.reference.height()],
                              "rendered": [img.width(), img.height()],
                              "enabled_clips": sorted(bank.clips), "draft_art": args.draft_art}))
            result = verify_render(window, img)
            if result == 0 and mode.silhouette:
                # The canonical sprite has a transparent corner and painted
                # interior. Verify the surface buffer, not a desktop screenshot.
                has_cutout = img.hasAlphaChannel() and img.pixelColor(0, 0).alpha() == 0
                has_shape = not window.mask().isEmpty() and window.mask() != QRegion(window.rect())
                if not (has_cutout and has_shape):
                    print("Wayland silhouette is missing alpha or its input mask.", file=sys.stderr)
                    result = 1
            app.exit(result)
        QTimer.singleShot(100, finish)
        return app.exec()

    path = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppConfigLocation))
    instance = Instance(path)
    if not instance.primary:
        if instance.signal_primary():
            return 0
        print("Pampi is already starting or its window cannot be reached.", file=sys.stderr)
        return 2
    try:
        ctrl = Controller(app, bank, mode, path / "settings.json")
        if args.gnome_compact:
            try:
                ctrl.enable_compact_workspaces()
            except ImportError:
                print("GNOME compact mode requires QtDBus; ordinary Pampi remains available.", file=sys.stderr)
        instance.show_requested.connect(ctrl.show)
        return app.exec()
    finally:
        instance.close()
