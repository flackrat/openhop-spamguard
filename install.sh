#!/usr/bin/env bash
# Installs openHop SpamGuard next to a native openHop Repeater install.
set -euo pipefail
cd "$(dirname "$0")"

if [ "$(id -u)" != 0 ]; then
  echo "Run the installer with sudo:  sudo bash install.sh" >&2
  exit 1
fi
if [ "$(ps -p 1 -o comm= 2>/dev/null)" != "systemd" ] || ! command -v systemctl >/dev/null; then
  echo "SpamGuard needs systemd to run as a service (Raspberry Pi OS, Debian and Ubuntu all have it)." >&2
  echo "It can't be installed inside a Docker container or on a system without systemd." >&2
  exit 1
fi
# New installs on an openHop that can run plugins should use the plugin instead. Existing installs
# (updates, which re-run this script) carry on as before, and --legacy installs this way regardless.
if [ ! -f /etc/systemd/system/openhop-spamguard.service ] && [ "${1:-}" != "--legacy" ] && [ "${1:-}" != "--force" ] \
   && /opt/openhop_repeater/venv/bin/python -I -c "import repeater.plugins.manager" 2>/dev/null; then
  echo "Your openHop can run plugins, so the recommended way to install SpamGuard is as an openHop plugin:"
  echo "  1. Download the openhop_spamguard-...-py3-none-any.whl file from"
  echo "     https://github.com/flackrat/openhop-spamguard/releases/latest"
  echo "  2. In openHop's dashboard: System > Plugins > Install wheel, and pick that file."
  echo "  3. Paste an openHop API token into SpamGuard's plugin settings (api_key), then enable it."
  echo "Guide: https://github.com/flackrat/openhop-spamguard/blob/main/docs/openhop-plugin.md"
  echo "To install SpamGuard as its own service anyway, run: sudo bash install.sh --legacy"
  exit 0
fi
# SpamGuard installed as an openHop plugin already? Two copies on one repeater would fight over its rules.
if [ -d /var/lib/openhop_repeater/plugins/openhop-spamguard ] && [ ! -f /etc/systemd/system/openhop-spamguard.service ] \
   && [ "${1:-}" != "--force" ]; then
  echo "SpamGuard is already installed in openHop as a plugin (System > Plugins in openHop's dashboard)." >&2
  echo "That's the recommended way to run it, so there's nothing more to install. Only one SpamGuard can" >&2
  echo "look after a repeater at a time; to use this install instead, uninstall the plugin first." >&2
  exit 1
fi
if [ ! -x /opt/openhop_repeater/venv/bin/python ]; then
  echo "openHop wasn't found at /opt/openhop_repeater." >&2
  echo "SpamGuard needs openHop installed natively with its own installer (manage.sh install), not with Docker." >&2
  echo "See docs/openhop-fresh-install.md" >&2
  exit 1
fi
if ! id repeater >/dev/null 2>&1; then
  echo "openHop's service user 'repeater' doesn't exist - is openHop installed with its own installer?" >&2
  exit 1
fi
if ! command -v curl >/dev/null; then
  echo "Note: curl isn't installed, so the Update button won't work. Install it with: sudo apt install curl"
fi

/opt/openhop_repeater/venv/bin/python -c "import Crypto, yaml" \
  || { echo "pycryptodome/PyYAML missing from openHop's venv" >&2; exit 1; }

install -d /opt/openhop_spamguard /etc/openhop_spamguard
install -m 0755 spamguard.py /opt/openhop_spamguard/spamguard.py
install -m 0644 ui.html /opt/openhop_spamguard/ui.html
install -m 0755 replay.py /opt/openhop_spamguard/replay.py
install -m 0644 campaign_ledger.py /opt/openhop_spamguard/campaign_ledger.py
install -m 0755 tune-openhop.sh /opt/openhop_spamguard/tune-openhop.sh
install -m 0755 update.sh /opt/openhop_spamguard/update.sh
install -m 0755 uninstall.sh /opt/openhop_spamguard/uninstall.sh

if [ ! -f /etc/openhop_spamguard/config.yaml ]; then
  install -m 0640 -o root -g repeater config.yaml /etc/openhop_spamguard/config.yaml
  echo "Created /etc/openhop_spamguard/config.yaml"
elif ! grep -q "^sensitivity:" /etc/openhop_spamguard/config.yaml; then
  # Upgrading from v4 or earlier: carry over the token, mode and web settings,
  # then switch to the new, simpler config file.
  cp /etc/openhop_spamguard/config.yaml /etc/openhop_spamguard/config.yaml.old
  /opt/openhop_repeater/venv/bin/python - << 'PY'
import yaml, re
old = yaml.safe_load(open("/etc/openhop_spamguard/config.yaml.old")) or {}
text = open("config.yaml").read()
def put(key, value):
    global text
    text = re.sub(rf'^{key}:.*$', f'{key}: {value}', text, count=1, flags=re.M)
if old.get("api_key"):
    put("api_key", '"%s"' % old["api_key"])
mode = old.get("mode") or ("protect" if old.get("action") == "drop" else "monitor")
put("mode", mode)
for k in ("openhop_url", "listen_api_key"):
    if old.get(k) is not None:
        put(k, '"%s"' % old[k])
if old.get("listen_port"):
    put("listen_port", old["listen_port"])
open("/etc/openhop_spamguard/config.yaml", "w").write(text)
PY
  chown root:repeater /etc/openhop_spamguard/config.yaml
  chmod 0640 /etc/openhop_spamguard/config.yaml
  echo "Upgraded your config to the new format (old one saved as config.yaml.old)"
else
  echo "Keeping existing /etc/openhop_spamguard/config.yaml"
fi

# --- web page password (offered on a fresh install; never changed on an update) ---
# A new install asks whether to protect the web page's changes with a password and makes a random one.
# Updates, scripted installs and installs that already have a password are left alone. SG_PASSWORD=0 skips it, =1 accepts it.
SG_CONF_FILE=${SG_CONF_FILE:-/etc/openhop_spamguard/config.yaml}
if grep -qE '^listen_api_key:\s*(""|'"''"')?\s*(#.*)?$' "$SG_CONF_FILE" 2>/dev/null; then
  want=${SG_PASSWORD:-}
  if [ -z "$want" ] && [ -t 0 ] && [ -t 1 ]; then
    read -r -p "Protect the SpamGuard web page with a password? Anyone on your network can change settings without one. [Y/n] " ans || ans=n
    case "${ans:-y}" in [nN]*) want=0 ;; *) want=1 ;; esac
  fi
  if [ "$want" = 1 ]; then
    pw=$(/opt/openhop_repeater/venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(18))')
    sed -i -E "s|^listen_api_key:.*$|listen_api_key: \"$pw\"|" "$SG_CONF_FILE"
    echo "Web page password set. Write it down, the page asks for it once:  $pw"
    echo "(It is stored in $SG_CONF_FILE as listen_api_key.)"
  elif [ -z "$want" ]; then
    echo "Tip: the web page has no password. To set one, put listen_api_key: \"something long\" in $SG_CONF_FILE."
  fi
fi

# openHop rule-check fix: a bug fix for openHop's rule checker (see README), applied
# automatically, with a backup; undo with: sudo bash /opt/openhop_spamguard/tune-openhop.sh --undo
echo
bash /opt/openhop_spamguard/tune-openhop.sh --rulefix || true
# Offer the openHop speed fix (asks first; skipped when not run from a terminal).
bash /opt/openhop_spamguard/tune-openhop.sh || true
echo

install -m 0644 openhop-spamguard.service /etc/systemd/system/openhop-spamguard.service
# "Update" button on the web page: SpamGuard drops a request file, this root-owned
# service carries it out. Nothing updates unless you ask.
install -m 0644 openhop-spamguard-update.path /etc/systemd/system/openhop-spamguard-update.path
install -m 0644 openhop-spamguard-update.service /etc/systemd/system/openhop-spamguard-update.service
systemctl daemon-reload
systemctl enable openhop-spamguard >/dev/null
systemctl enable --now openhop-spamguard-update.path >/dev/null 2>&1 || true

if grep -q PASTE_OPENHOP_API_TOKEN_HERE /etc/openhop_spamguard/config.yaml; then
  echo
  echo "Next: put your openHop API token in the config, then start it:"
  echo "  sudo nano /etc/openhop_spamguard/config.yaml"
  echo "  sudo systemctl start openhop-spamguard"
else
  systemctl restart openhop-spamguard
  echo "SpamGuard (re)started."
fi
echo "Status page: http://$(hostname -I | awk '{print $1}'):8091/"
