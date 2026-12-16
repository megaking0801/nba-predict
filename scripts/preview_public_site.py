"""Render the public site from fake data (no DB, no network) for a visual check.

    python scripts/preview_public_site.py [--mode sc|elo|none|all] [--out data_local/site-public-preview]

Writes <out>/<mode>/ for each mode (open <out>/sc/index.html in a browser; use a 375px-wide window for the
phone layout, and the browser's dark-mode emulation for the dark palette). Refuses any other --out path.
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests import public_fakes as F  # noqa: E402
from webui.public import build  # noqa: E402

ALLOWED_OUT = (ROOT / "data_local" / "site-public-preview").resolve()
MODES = ("sc", "elo", "none")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", default="all", choices=[*MODES, "all"])
    ap.add_argument("--out", default=str(ALLOWED_OUT))
    args = ap.parse_args(argv)
    out = Path(args.out).resolve()
    if out != ALLOWED_OUT:
        print(f"refusing --out {out}: the preview only writes to {ALLOWED_OUT}")
        return 2
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    for mode in (MODES if args.mode == "all" else (args.mode,)):
        # none: the withdrawn-model look (schedule only); keep the prediction rows out
        db = F.scenario(mode, with_live=mode != "none", evil="light")
        pages = build.build(db.run, out / mode, F.NOW)
        n_files = sum(1 for p in (out / mode).rglob("*") if p.is_file())
        print(f"[{mode}] {len(pages)} pages, {sum(p.indexable for p in pages)} indexable, "
              f"{n_files} files -> file://{out / mode / 'index.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
