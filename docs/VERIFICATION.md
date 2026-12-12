# Pampi verification log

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
