# Pampi Search Activity

Optional experiment for Chromium browsers and Pampi on Linux. No browser
registration is performed by the bundle or by Pampi. Only activity or blur
of a real search field is relayed locally after clicking the extension's
icon on that page. It doesn't read the query, URL or the address bar.

## Isolated manual check

1. Extract the archive into a new directory. Inside, `extension/` is the
   unpacked extension, `native-host/` is separate, and `fixture/` is a static test page.
2. Start a test copy of the browser with both a temporary `XDG_CONFIG_HOME`
   and a temporary `--user-data-dir`, separate from your ordinary profile.
   Do not sign in. In that copy, open the extensions page, enable Developer
   mode and load the extracted `extension/` directory.
3. Copy its one extension ID. From the extracted directory, run
   `python3 native-host/host_manifest.py EXTENSION_ID` to print the proposed
   manifest. Check that the host path points to the extracted executable
   and there is exactly one allowed origin. For a live test, place that
   manifest only in the test browser's NativeMessagingHosts directory under
   the temporary configuration root. Restart that test browser if needed.
4. Serve `fixture/` only on loopback and open its local test page. Start Pampi
   with the browser source enabled and quiet work mode off. Click the
   extension icon, then type a dummy word in Search. Move focus to another
   field and verify that the ear settles. Ordinary and password fields
   must not trigger activity.
5. Close the test browser and remove that temporary profile and configuration.
   Do not register the test manifest in your normal browser profile.

There is no installer and no security-bypass flag. See the project
`docs/WORK_SIGNALS.md` for current verification limits.
