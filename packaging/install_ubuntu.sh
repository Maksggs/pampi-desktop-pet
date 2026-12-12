#!/usr/bin/env bash
# Install or remove a bundled local Ubuntu preview for the current account.
set -euo pipefail

fail() { printf '%s\n' "$*" >&2; exit 2; }
source_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
data=${XDG_DATA_HOME:-"$HOME/.local/share"}
[[ $data = /* && $data != / ]] || fail 'XDG_DATA_HOME must be absolute and not /'
case $data in
    *$'\n'*|*$'\t'*|*'"'*|*'\'*|*'$'*|*'`'*|*'%'*) fail 'Unsupported character in data path' ;;
esac
app="$data/pampi-desktop-pet"
entry="$data/applications/io.github.maksggs.Pampi.desktop"
marker='pampi-desktop-pet-ubuntu-preview-v1'

case ${1:-install} in
    install)
        [[ $# -le 1 ]] || fail 'Usage: bash install_ubuntu.sh [install|uninstall]'
        [[ -x "$source_dir/Pampi/Pampi" && -d "$source_dir/Pampi/_internal" ]] || fail 'Extract the full Pampi archive first'
        [[ ! -e $app && ! -L $app && ! -e $entry && ! -L $entry ]] || fail 'Existing Pampi folder or launcher. Uninstall the previous preview first.'
        mkdir -p -- "$data/applications"
        app_temp=$(mktemp -d "$data/.pampi-new.XXXXXX")
        entry_temp=$(mktemp "$data/applications/.pampi-new.XXXXXX")
        trap 'rm -rf -- "$app_temp"; rm -f -- "$entry_temp"' EXIT
        cp -a -- "$source_dir/Pampi" "$app_temp/Pampi"
        cp -- "$source_dir/install_ubuntu.sh" "$app_temp/install_ubuntu.sh"
        printf '%s\n' "$marker" > "$app_temp/.pampi-install"
        printf '[Desktop Entry]\nType=Application\nName=Pampi\nName[ru]=Пампи\nExec="%s/Pampi/Pampi"\nIcon=face-smile\nTerminal=false\nCategories=Utility;\nX-Pampi-Managed=true\n' "$app" > "$entry_temp"
        chmod 644 "$entry_temp"
        mv -T --no-clobber -- "$app_temp" "$app"
        [[ ! -e $app_temp ]] || fail 'Pampi directory appeared while installing'
        mv -T --no-clobber -- "$entry_temp" "$entry"
        [[ ! -e $entry_temp ]] || fail 'Launcher appeared while installing; the binary is still installed'
        printf 'Installed: %s\n' "$app/Pampi/Pampi"
        ;;
    uninstall)
        [[ $# -le 1 ]] || fail 'Usage: bash install_ubuntu.sh [install|uninstall]'
        [[ -d $app && ! -L $app && -f "$app/.pampi-install" && ! -L "$app/.pampi-install" ]] || fail 'Pampi installer marker not found'
        [[ $(cat -- "$app/.pampi-install") = "$marker" ]] || fail 'Unrecognized Pampi installer marker'
        if [[ -e $entry || -L $entry ]]; then
            [[ -f $entry && ! -L $entry ]] && grep -Fxq 'X-Pampi-Managed=true' "$entry" || fail 'Unrecognized launcher; left unchanged'
            rm -- "$entry"
        fi
        rm -rf -- "$app"
        printf '%s\n' 'Removed Pampi. User preferences were kept.'
        ;;
    *) fail 'Usage: bash install_ubuntu.sh [install|uninstall]' ;;
esac
