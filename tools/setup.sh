#!/bin/sh
# One-time setup: Python venv with the barcode libraries + Garmin developer signing key.
set -e
cd "$(dirname "$0")/.."

if command -v uv >/dev/null 2>&1; then
    # uv picks (or downloads) a suitable Python itself
    [ -d .venv ] || uv venv --python '>=3.10' .venv
    uv pip install --python .venv/bin/python -q -r requirements.txt
else
    PY=""
    for c in $(ls $(echo "$PATH" | tr ':' ' ') 2>/dev/null | grep -E '^python3\.[0-9]+$' | sort -t. -k2 -nr -u) python3; do
        if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
            PY="$c"; break
        fi
    done
    if [ -z "$PY" ]; then
        echo "Python 3.10+ not found. Install it with:  brew install uv  (or brew install python@3.12)"; exit 1
    fi
    [ -d .venv ] || { echo "Creating .venv with $PY"; "$PY" -m venv .venv; }
    .venv/bin/pip install -q --upgrade pip
    .venv/bin/pip install -q -r requirements.txt
fi
echo "Python packages installed ($(.venv/bin/python --version))."

if [ ! -f developer_key.der ]; then
    openssl genrsa -out developer_key.pem 4096 2>/dev/null
    openssl pkcs8 -topk8 -inform PEM -outform DER -in developer_key.pem -out developer_key.der -nocrypt
    rm developer_key.pem
    echo "Created developer_key.der (keep it: the watch only accepts updates signed with the same key)."
fi

if ! /usr/libexec/java_home >/dev/null 2>&1; then
    echo "WARNING: no Java found. Install it with:  brew install --cask temurin"
fi
if [ ! -f "$HOME/Library/Application Support/Garmin/ConnectIQ/current-sdk.cfg" ]; then
    echo "WARNING: Connect IQ SDK not found. Install it with the SDK Manager (see README)."
fi
echo "Setup done. Activate with:  source .venv/bin/activate"
