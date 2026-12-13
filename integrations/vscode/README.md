# Pampi Work Signals

Optional local activity hints for the Pampi desktop pet on Linux. Off by default.
In VS Code, enable the application setting `pampi.workSignals`. In Pampi,
enable VS Code in the Work reactions menu and turn off quiet mode for work reactions.
Either side can be disabled independently.

The extension sends only the events `activity` and `blur` over a local Unix
socket. It doesn't read document text, names, URI, keys, or the terminal,
and it doesn't make any network requests.
