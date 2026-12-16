"""Train / gate / (optionally) activate the public margin model. Reads bdl_* only.

    python -m jobs.train_sc --dry-run [--alpha-sensitivity]      # read-only connection, never writes
    python -m jobs.train_sc --model margin_sc|margin_elo         # WRITES bdl_model_registry (inactive); needs consent
    python -m jobs.train_sc --model margin_sc --activate         # also activates when every check passes; separate consent
    python -m jobs.train_sc --model auto                         # the model named by the confirmation decision; no
                                                                 # decision (or decision none) -> prints, writes nothing, exit 0
    --rebaseline: let the promotion guard skip its Brier comparison when the eval set differs from the active
                  version's. It needs the user's explicit consent; without it a mismatch fails closed.

Rules (plan docs/superpowers/plans/2026-12-16-stage-c-margin-sc.md):
- ridge alpha is fixed (config.SC_RIDGE_ALPHA, never searched); sigma = estimate_sigma(walk-forward residuals).
- Until bdl_oneshot says the confirmation finished, only data up to season 2024-25 is used and nothing is
  written (forced dry run). Afterwards only the model named by the confirmation decision may be trained.
- margin_sc: G1a + G2' + G3 here, G1b from the newest bdl_gate_checks row (fail closed), then the promotion guard (new games after the active version's eval_through_date, candidate walk-forward vs the
  active model's live predictions; see bdl_gates.promotion_check).
  margin_elo: G1a + G3 (no G1b), then the promotion guard.
- Activation needs trained_through >= SC_CONFIRM_THROUGH.
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from typing import List, Optional

from jobs import config
from jobs.bdl_gates import (check_gates_elo, check_gates_sc, eval_summary, g1b_row_verdict, promotion_check, win_metrics)
from jobs.bdl_model import (build_payload, confirmation_state, connect, cut_for_state, is_missing_table,
                            latest_gate_check, load_active_row, load_live_scored, next_version, save_model)
from jobs.config import CONFIG, ELO_MODEL_NAME, SC_MODEL_NAME
from jobs.evaluate import team_coverage, walk_forward
from jobs.model import estimate_sigma, fit_candidate
from jobs.score_features import build_score_table, load_bdl_bundles

AUTO_MODEL = "auto"
ALPHA_SENSITIVITY = (1.0, 3.0, 10.0, 30.0, 100.0)     # report-only (--alpha-sensitivity); never changes the alpha


def _read(fn, conn, *a):
    """A read that may hit a not-yet-created table in a dry run: treat as 'nothing there'."""
    try:
        return fn(conn, *a)
    except Exception as exc:
        if not is_missing_table(exc):
            raise
        conn.rollback()
        return None


def run(conn, *, model: str = SC_MODEL_NAME, activate: bool = False, dry_run: bool = False,
        rebaseline: bool = False, alpha_sensitivity: bool = False, now: Optional[dt.datetime] = None,
        echo=print) -> dict:
    now = now or dt.datetime.now(dt.timezone.utc)
    if model not in (SC_MODEL_NAME, ELO_MODEL_NAME, AUTO_MODEL):
        return {"status": "refused", "reasons": [f"unknown model {model}"], "promote": False}
    state = confirmation_state(conn)
    if model == AUTO_MODEL:
        if not state["finished"] or state["decision"] not in (SC_MODEL_NAME, ELO_MODEL_NAME):
            echo(f"[train_sc] auto: no usable confirmation decision (finished={state['finished']}, "
                 f"decision={state['decision']!r}): nothing trained, nothing written")
            return {"status": "no_decision", "promote": False, "model": None,
                    "reasons": [f"decision is {state['decision']!r} (finished={state['finished']})"]}
        model = state["decision"]
        echo(f"[train_sc] auto: confirmation decision is {model}")
    reasons: List[str] = []
    if not state["finished"]:
        dry_run = True
        echo("[train_sc] confirmation not finished: dev data only (season <= 2024-25), forced dry run")
    elif not dry_run and state["decision"] != model:
        return {"status": "refused", "promote": False,
                "reasons": [f"decision is {state['decision']!r}; refusing to train {model}"]}

    table = build_score_table(load_bdl_bundles(conn))
    table, confirmed = cut_for_state(conn, table)
    alpha = config.SC_RIDGE_ALPHA
    is_sc = model == SC_MODEL_NAME
    features = list(config.SC_FEATURES) if is_sc else ["elo_diff"]
    wf = lambda kind, **kw: walk_forward(table, kind, cfg=CONFIG, ridge_alpha=alpha, **kw)
    cand = wf("ridge", features=features) if is_sc else wf("elo")
    const = wf("const")
    elo = cand if not is_sc else wf("elo")
    if cand.empty or const.empty or elo.empty:
        return {"status": "refused", "promote": False, "reasons": ["no walk-forward predictions"]}
    m_cand, m_const, m_elo = win_metrics(cand), win_metrics(const), win_metrics(elo)
    team_ok = team_coverage(table)
    g1b_row = None
    if is_sc:
        gates_ok, gate_reasons = check_gates_sc(m_cand, m_const, m_elo, team_ok)
        g1b_row = latest_gate_check(conn)
        g1b_ok, g1b_reasons = g1b_row_verdict(g1b_row, now, config.SC_CONFIG_HASH)
    else:
        gates_ok, gate_reasons = check_gates_elo(m_cand, m_const, team_ok)
        g1b_ok, g1b_reasons = True, []
    active = _read(load_active_row, conn, model)
    live_rows = None
    if active and active["metrics"].get("eval_through_date"):
        through = dt.date.fromisoformat(str(active["metrics"]["eval_through_date"])[:10])
        live_rows = _read(load_live_scored, conn, model, active["model_version"], through)
    promo = promotion_check(cand, active["metrics"] if active else None, live_rows, rebaseline=rebaseline)
    promo_ok, promo_reason = promo["ok"], promo["reason"]
    reasons = gate_reasons + g1b_reasons + ([] if promo_ok else [promo_reason])
    promote = gates_ok and g1b_ok and promo_ok
    echo(f"[train_sc] {model}: n={m_cand['n']} MAE={m_cand['mae']:.3f} const={m_const['mae']:.3f} "
         f"winBrier={m_cand['win_brier']:.4f} slope={m_cand['cal_slope']:.3f} icpt={m_cand['cal_intercept']:.3f} "
         f"bias={m_cand['bias']:.3f} | gates={'pass' if gates_ok else 'FAIL'} g1b={'pass' if g1b_ok else 'FAIL'} "
         f"promotion={'ok' if promo_ok else 'BLOCK'}")
    for r in reasons:
        echo(f"[train_sc]   {r}")
    out = {"model": model, "promote": promote, "reasons": reasons, "metrics": m_cand, "const": m_const, "elo": m_elo}
    if alpha_sensitivity:
        sens = {}
        for a in ALPHA_SENSITIVITY:
            p = walk_forward(table, "ridge", cfg=CONFIG, ridge_alpha=a, features=features)
            sens[str(a)] = None if p.empty else win_metrics(p)["mae"]
        base = sens.get(str(alpha))
        better = {k: v for k, v in sens.items() if v is not None and base is not None and v < base - 0.01}
        out["alpha_sensitivity"] = {"mae_by_alpha": sens, "better_than_fixed_by_more_than_0.01": better}
        echo(f"[train_sc] alpha sensitivity (report only): {sens}; better by > 0.01: {better or 'none'}")
    if dry_run:
        out["status"] = "dry_run"
        return out

    el = table[table["eligible"]]
    if len(el) < CONFIG.MIN_TRAIN_ROWS:
        return dict(out, status="refused", promote=False, reasons=reasons + ["too few eligible rows"])
    trained_through = el["date"].max()
    if trained_through < config.SC_CONFIRM_THROUGH:
        return dict(out, status="refused", promote=False,
                    reasons=[f"trained_through {trained_through} < SC_CONFIRM_THROUGH {config.SC_CONFIRM_THROUGH}"]
                    + reasons)
    fitted = fit_candidate("ridge", el[features].values, el["margin"].values, ridge_alpha=alpha)
    sigma = estimate_sigma((cand["margin"] - cand["mu"]).values)
    summary = eval_summary(cand)
    version = next_version(conn, model, now.date())
    payload = build_payload(fitted, features, sigma, "ridge" if is_sc else "elo", trained_through,
                            {"walk_forward": m_cand})
    metrics = {**summary, **m_cand, "sigma": sigma, "baseline_const": m_const, "baseline_elo": m_elo,
               "decision": state["decision"], "config_hash": config.CONFIG_HASH}
    gates = {"passed": promote, "reasons": reasons, "g1a_g2_g3": {"passed": gates_ok, "reasons": gate_reasons},
             "g1b": {"passed": g1b_ok, "reasons": g1b_reasons, "row": g1b_row_summary(g1b_row)},
             "promotion": promo_reason, "promotion_detail": promo, "rebaseline": rebaseline}
    do_activate = bool(activate and promote)
    save_model(conn, model, version, payload, feature_set=config.SC_FEATURE_SET if is_sc else "elo1",
               feature_names=features, ridge_alpha=alpha, trained_rows=int(len(el)),
               trained_through=trained_through, eval_through_date=cand["date"].max(), metrics=metrics,
               gates=gates, activate=do_activate)
    echo(f"[train_sc] saved {model} {version} ({'ACTIVE' if do_activate else 'inactive'}) sigma={sigma:.2f} "
         f"rows={len(el)} trained_through={trained_through}")
    return dict(out, status="activated" if do_activate else "saved_inactive", version=version, sigma=sigma)


def g1b_row_summary(row) -> Optional[dict]:
    if not row:
        return None
    keep = ("check_id", "run_at", "through_date", "n_paired", "mean", "lo", "hi", "pass")
    return {k: row.get(k) for k in keep}


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m jobs.train_sc")
    ap.add_argument("--model", default=SC_MODEL_NAME, choices=[SC_MODEL_NAME, ELO_MODEL_NAME, AUTO_MODEL])
    ap.add_argument("--activate", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--rebaseline", action="store_true", help="needs the user's explicit consent")
    ap.add_argument("--alpha-sensitivity", action="store_true", help="report only; never changes the alpha")
    args = ap.parse_args(argv)
    conn = connect(readonly=args.dry_run)
    try:
        out = run(conn, model=args.model, activate=args.activate, dry_run=args.dry_run,
                  rebaseline=args.rebaseline, alpha_sensitivity=args.alpha_sensitivity)
    finally:
        conn.close()
    return 0 if out["status"] in ("dry_run", "activated", "saved_inactive", "no_decision") else 1


if __name__ == "__main__":
    sys.exit(main())
