#!/usr/bin/env bash
# One-shot setup for a fresh clone: data repo, Python 3.11 venv, dependencies, DATABASE_URL.
#
#   scripts/setup.sh              # data + env + secrets + connection check
#   scripts/setup.sh --with-tests # also run the test suite (about 3 minutes)
#
# Code (public):  https://github.com/megaking0801/nba-predict
# Data (private): https://github.com/megaking0801/nba-predict-data, cloned into data/ (gitignored here)
#
# The only secret is DATABASE_URL. It goes to .streamlit/secrets.toml (gitignored, mode 600),
# never to the repo. Re-running is safe: an existing working secrets file is kept.
set -euo pipefail

cd "$(dirname "$0")/.."
ROOT=$PWD
VENV="$ROOT/.venv"
SECRETS="$ROOT/.streamlit/secrets.toml"
DATA_REPO="https://github.com/megaking0801/nba-predict-data.git"

# --- 0. data repo ----------------------------------------------------------
if [ -d "$ROOT/data/.git" ]; then
  git -C "$ROOT/data" pull -q --ff-only && echo "[setup] data repo up to date"
elif git clone -q "$DATA_REPO" "$ROOT/data"; then
  echo "[setup] cloned data repo into data/"
else
  echo "[setup] could not clone $DATA_REPO (private): run 'gh auth login' first, then re-run setup"
  exit 1
fi

# Run each candidate instead of only looking it up: on Windows `python3` is often a
# Microsoft Store stub that exists but does not run, and `python` has no version in its name.
find_python() {
  for p in python3.13 python3.12 python3.11 python3.10 python3 python; do
    if "$p" -c 'import sys; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1; then
      command -v "$p"; return 0
    fi
  done
  return 1
}

# Windows venvs keep their executables in Scripts/, every other platform in bin/.
venv_bin() {
  if [ -d "$1/Scripts" ]; then echo "$1/Scripts"; else echo "$1/bin"; fi
}

# --- 1. venv ---------------------------------------------------------------
if [ ! -x "$(venv_bin "$VENV")/python" ]; then
  if PY=$(find_python); then
    echo "[setup] using $PY"
    "$PY" -m venv "$VENV"
  else
    echo "[setup] no Python >= 3.10 found; installing 3.11 with uv (in .venv-uv/)"
    python3 -m venv "$ROOT/.venv-uv"
    UV_BIN=$(venv_bin "$ROOT/.venv-uv")
    "$UV_BIN/python" -m pip install -q uv
    "$UV_BIN/uv" python install 3.11
    "$UV_BIN/uv" venv --python 3.11 "$VENV"
  fi
fi
PYTHON="$(venv_bin "$VENV")/python"
UV="$(venv_bin "$ROOT/.venv-uv")/uv"
if [ -x "$UV" ]; then
  "$UV" pip install --python "$PYTHON" -q -r requirements.txt pytest
else
  "$PYTHON" -m pip install -q -r requirements.txt pytest
fi
echo "[setup] environment ready: $("$PYTHON" --version)"

# --- 2. DATABASE_URL -------------------------------------------------------
check_db() {
  "$PYTHON" - <<'EOF'
import sys, tomllib
import psycopg2
try:
    with open(".streamlit/secrets.toml", "rb") as f:
        url = tomllib.load(f)["DATABASE_URL"]
    psycopg2.connect(url, connect_timeout=10, sslmode="require").close()
except Exception as e:
    msg = str(e).strip().splitlines()[0] if str(e).strip() else type(e).__name__
    print("[setup] DB connection FAILED:", type(e).__name__, "-", msg[:100].split("@")[0])
    sys.exit(1)
print("[setup] DB connection OK")
EOF
}

if [ -f "$SECRETS" ] && check_db; then
  echo "[setup] keeping existing $SECRETS"
else
  echo
  echo "Supabase dashboard -> Project -> Connect -> URI (Session pooler)."
  echo "Paste the URI as shown, with its [YOUR-PASSWORD] / [YOUR-DATABASE-PASSWORD] placeholder:"
  read -r URI
  printf "Database password (hidden): "
  read -r -s PW
  echo
  mkdir -p "$ROOT/.streamlit"
  # URL-encode the password and write the file without echoing either value.
  # MSYS2_ENV_CONV_EXCL stops Git Bash from rewriting values that look like paths (e.g. "/abc").
  MSYS2_ENV_CONV_EXCL="URI;PW" URI="$URI" PW="$PW" "$PYTHON" - <<'EOF'
import os, sys
from urllib.parse import quote
uri, pw = os.environ["URI"].strip(), os.environ["PW"]
# Supabase has shown both [YOUR-PASSWORD] and [YOUR-DATABASE-PASSWORD].
placeholder = next((p for p in ("[YOUR-PASSWORD]", "[YOUR-DATABASE-PASSWORD]") if p in uri), None)
if placeholder is None:
    sys.exit("URI must contain the [YOUR-PASSWORD] or [YOUR-DATABASE-PASSWORD] placeholder")
url = uri.replace(placeholder, quote(pw, safe=""))
with open(".streamlit/secrets.toml", "w") as f:
    f.write('DATABASE_URL = "%s"\n' % url)
os.chmod(".streamlit/secrets.toml", 0o600)
EOF
  unset PW URI
  check_db || { echo "[setup] fix the URI or password and re-run scripts/setup.sh"; exit 1; }
fi

# --- 3. tests (optional) ---------------------------------------------------
if [ "${1:-}" = "--with-tests" ]; then
  "$PYTHON" -m pytest tests -q -p no:cacheprovider
fi

echo "[setup] done. Run read-only jobs with: scripts/run.sh jobs.playbook totals"
