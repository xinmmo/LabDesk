#!/bin/sh
set -eu
umask 077

if [ "$(id -u)" -eq 0 ]; then
    echo "Run this script as the desktop user, without sudo." >&2
    exit 1
fi
source_dir=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
target="$HOME/LabDesk"
config_home="$HOME/.config"
for file in desk.py start.sh labdesk.desktop labdesk-terminal.service ide_access.py ide_prompt.py; do
    if [ ! -f "$source_dir/$file" ]; then
        echo "Missing $file. Run the installer from the complete Board directory." >&2
        exit 1
    fi
done

sudo apt-get update
sudo apt-get install -y python3 python3-pyqt5 python3-requests python3-psutil \
    python3-serial python3-pil python3-dbus python3-gi python3-cryptography \
    bluez dbus fonts-noto-cjk x11-xserver-utils curl \
    poppler-utils alsa-utils pulseaudio-utils openssh-server gcc g++

mkdir -p "$target" "$config_home/autostart" "$config_home/systemd/user/default.target.wants"
python3 - "$source_dir" "$target" <<'PY'
import shutil
import sys
import tempfile
from pathlib import Path

source, target = (Path(path).resolve() for path in sys.argv[1:])
if source != target:
    suffixes = {'.py', '.png', '.ico', '.js', '.html', '.service', '.socket', '.sh'}
    files = [path for path in source.iterdir()
             if path.suffix in suffixes or path.name.startswith('LICENSE-') or path.name in
             {'labdesk.desktop', 'py.json', 'weather_cities.json'}]
    files.extend((source / 'sounds').glob('*.wav'))
    for path in files:
        if not path.is_file() or path.is_symlink():
            continue
        destination = target / path.relative_to(source)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=destination.parent) as staging:
            staged = Path(staging) / path.name
            shutil.copy2(path, staged)
            staged.replace(destination)
PY

chmod u+x "$target/start.sh"
install -d -m 700 "$HOME/.ssh"
if [ ! -e "$HOME/.ssh/authorized_keys" ]; then
    touch "$HOME/.ssh/authorized_keys"
fi

python3 - "$target" "$config_home" <<'PY'
import sys
from pathlib import Path

target, config = map(Path, sys.argv[1:])
template = (target / 'labdesk.desktop').read_text(encoding='utf8')
command = str(target / 'start.sh')
for char in ('\\', '"', '$', chr(96)):
    command = command.replace(char, '\\' + char)
command = command.replace('%', '%%').replace('\\', '\\\\')
entry = '\n'.join(f'Exec="{command}"' if line.startswith('Exec=') else line
                  for line in template.splitlines()) + '\n'
(target / 'labdesk.desktop').write_text(entry, encoding='utf8')
(config / 'autostart/labdesk.desktop').write_text(entry, encoding='utf8')
PY

unit=labdesk-terminal.service
install -m 644 "$target/$unit" "$config_home/systemd/user/$unit"
ln -sfn "../$unit" "$config_home/systemd/user/default.target.wants/$unit"
sudo systemctl enable --now bluetooth.service ssh.service

if getent group dialout >/dev/null && ! id -nG | tr ' ' '\n' | grep -qx dialout; then
    sudo usermod -aG dialout "$(id -un)"
fi

# Before the first desktop login there might be no user systemd instance.
if [ -z "${XDG_RUNTIME_DIR:-}" ]; then
    export XDG_RUNTIME_DIR="/run/user/$(id -u)"
fi
if systemctl --user show-environment >/dev/null 2>&1; then
    systemctl --user daemon-reload
    systemctl --user restart "$unit"
fi
echo "LabDesk installed in $target. Log in to the X11 desktop again to start it."
echo "Existing data, voice models and SSH authorized keys were preserved."
