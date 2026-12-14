#!/usr/bin/env bash
# Verify the extracted Ubuntu candidate without touching the actual profile.
set -euo pipefail
[[ $# == 1 ]] || { printf 'Usage: %s EXTRACTED_ARCHIVE\n' "$0" >&2; exit 2; }
bundle=$(cd -- "$1" && pwd)
[[ -f "$bundle/install_ubuntu.sh" && -x "$bundle/Pampi/Pampi" ]]
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
export XDG_DATA_HOME="$scratch/Данные Пампи"
export XDG_CONFIG_HOME="$scratch/config"
export QT_QPA_PLATFORM=offscreen
app="$XDG_DATA_HOME/pampi-desktop-pet"
entry="$XDG_DATA_HOME/applications/io.github.maksggs.Pampi.desktop"
mkdir -p "$XDG_CONFIG_HOME/Pampi"
printf 'keep\n' > "$XDG_CONFIG_HOME/Pampi/sentinel"
bash "$bundle/install_ubuntu.sh" install
[[ -x "$app/Pampi/Pampi" && -f "$entry" ]]
grep -Fxq "Exec=\"$app/Pampi/Pampi\"" "$entry"
cmp -- "$bundle/Pampi/Pampi" "$app/Pampi/Pampi"
if bash "$bundle/install_ubuntu.sh" install >"$scratch/reinstall.log" 2>&1; then
    printf 'Installer overwrote an existing preview\n' >&2
    exit 1
fi
cmp -- "$bundle/Pampi/Pampi" "$app/Pampi/Pampi"
env -u PYTHONPATH PATH=/nonexistent "$app/Pampi/Pampi" --smoke
env -u PYTHONPATH PATH=/nonexistent "$app/Pampi/Pampi" --smoke --game-preview
bash "$app/install_ubuntu.sh" uninstall
[[ ! -e "$app" && ! -e "$entry" ]]
[[ $(cat "$XDG_CONFIG_HOME/Pampi/sentinel") == keep ]]
printf 'Ubuntu installer round-trip passed; preferences retained.\n'
