"""Smart Setup Alerts & Trigger Rule Engine.

Evaluates:
  1. Custom User Alert Rules (price_above, price_below, pct_drop_day, rsi_oversold, rsi_overbought, venturi_squeeze, omni_strong_buy)
  2. Watchlist Live Triggers (STOP BREACHED, TARGET HIT, IN ENTRY ZONE)
  3. Automatic Portfolio & Market Setup Alerts (Omni-ML Strong Buys, Fluid Dynamics Venturi Breakouts, Portfolio SL Warnings)
"""

from __future__ import annotations

import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

import yfinance as yf

from .cache import get_portfolio_state, save_portfolio_state
from .scanner import _extract_symbol_df
from .technical import _safe_float

logger = logging.getLogger(__name__)

ALERT_RULES_KEY = "setup_alert_rules_v1"

VALID_RULE_TYPES = {
    "price_above": "Price Breaks Above (₹)",
    "price_below": "Price Drops Below (₹)",
    "pct_drop_day": "Intraday Dip Below (%)",
    "rsi_oversold": "RSI(14) Oversold (≤)",
    "rsi_overbought": "RSI(14) Overbought (≥)",
    "venturi_squeeze": "Fluid Venturi Breakout (Score ≥)",
    "omni_strong_buy": "Omni-ML Win Prob (≥ %)",
}

DEFAULT_STARTER_RULES: list[dict[str, Any]] = [
    {
        "id": "al-welcorp-sl",
        "symbol": "WELCORP",
        "rule_type": "price_below",
        "threshold": 2078.0,
        "severity": "critical",
        "note": "Hard structural support floor — trim 35% if closed below ₹2,078",
        "enabled": True,
        "acknowledged": False,
    },
    {
        "id": "al-welcorp-reclaim",
        "symbol": "WELCORP",
        "rule_type": "price_above",
        "threshold": 2270.0,
        "severity": "opportunity",
        "note": "20DMA reclaim — confirms short-term down-drift stabilized",
        "enabled": True,
        "acknowledged": False,
    },
    {
        "id": "al-bluejet-turn",
        "symbol": "BLUEJET",
        "rule_type": "price_above",
        "threshold": 520.0,
        "severity": "opportunity",
        "note": "50DMA trend reclaim on CFA Grade A contrast-media oligopoly",
        "enabled": True,
        "acknowledged": False,
    },
    {
        "id": "al-sjs-breakout",
        "symbol": "SJS",
        "rule_type": "price_above",
        "threshold": 2150.0,
        "severity": "opportunity",
        "note": "Weekly trend flip trigger on CFA Grade A+ auto HMI leader",
        "enabled": True,
        "acknowledged": False,
    },
    {
        "id": "al-aeroflex-break",
        "symbol": "AEROFLEX",
        "rule_type": "price_above",
        "threshold": 500.0,
        "severity": "opportunity",
        "note": "AI data-center liquid cooling breakout confirmation",
        "enabled": True,
        "acknowledged": False,
    },
    {
        "id": "al-racl-dip",
        "symbol": "RACLGEAR",
        "rule_type": "price_below",
        "threshold": 1860.0,
        "severity": "opportunity",
        "note": "Pullback entry zone from overbought RSI 78 (CFA A, Pio 8/9)",
        "enabled": True,
        "acknowledged": False,
    },
    {
        "id": "al-mtar-dip",
        "symbol": "MTARTECH",
        "rule_type": "price_below",
        "threshold": 6750.0,
        "severity": "opportunity",
        "note": "50DMA pullback entry zone (nuclear + Bloom Energy AI power)",
        "enabled": True,
        "acknowledged": False,
    },
    {
        "id": "al-kotak-sl",
        "symbol": "KOTAKBANK",
        "rule_type": "price_below",
        "threshold": 499.0,
        "severity": "critical",
        "note": "Hard swing stop-loss guard on new Kotak Bank position",
        "enabled": True,
        "acknowledged": False,
    },
    {
        "id": "al-happy-sl",
        "symbol": "HAPPYFORGE",
        "rule_type": "price_below",
        "threshold": 1743.0,
        "severity": "critical",
        "note": "Hard swing stop-loss guard on Happy Forgings position",
        "enabled": True,
        "acknowledged": False,
    },
]


def _load_rules() -> list[dict[str, Any]]:
    stored = get_portfolio_state(ALERT_RULES_KEY)
    if isinstance(stored, list):
        return stored
    now = datetime.now(timezone.utc).isoformat()
    seeded = [{**r, "created_at": now, "updated_at": now} for r in DEFAULT_STARTER_RULES]
    save_portfolio_state(ALERT_RULES_KEY, seeded)
    return seeded


def _save_rules(rules: list[dict[str, Any]]) -> None:
    save_portfolio_state(ALERT_RULES_KEY, rules)


def create_alert_rule(
    symbol: str,
    rule_type: str,
    threshold: float,
    note: str = "",
    severity: Optional[str] = None,
) -> dict[str, Any]:
    clean_sym = re.sub(r"-(BE|BZ|SM|BL|IL)$", "", symbol.strip().upper())
    if not clean_sym:
        raise ValueError("Symbol is required")
    if rule_type not in VALID_RULE_TYPES:
        raise ValueError(f"Unsupported rule_type: {rule_type}")

    sev = severity
    if sev not in ("critical", "opportunity", "info"):
        sev = "critical" if rule_type in ("price_below", "pct_drop_day") else "opportunity"

    now = datetime.now(timezone.utc).isoformat()
    rule = {
        "id": f"al-{str(uuid.uuid4())[:8]}",
        "symbol": clean_sym,
        "rule_type": rule_type,
        "threshold": round(float(threshold), 2),
        "severity": sev,
        "note": note.strip(),
        "enabled": True,
        "acknowledged": False,
        "created_at": now,
        "updated_at": now,
    }
    rules = _load_rules()
    rules.insert(0, rule)
    _save_rules(rules)
    return rule


def update_alert_rule(
    rule_id: str,
    enabled: Optional[bool] = None,
    acknowledged: Optional[bool] = None,
    threshold: Optional[float] = None,
    note: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    rules = _load_rules()
    for r in rules:
        if r["id"] == rule_id:
            if enabled is not None:
                r["enabled"] = bool(enabled)
            if acknowledged is not None:
                r["acknowledged"] = bool(acknowledged)
            if threshold is not None:
                r["threshold"] = round(float(threshold), 2)
                r["acknowledged"] = False
            if note is not None:
                r["note"] = note.strip()
            r["updated_at"] = datetime.now(timezone.utc).isoformat()
            _save_rules(rules)
            return r
    return None


def delete_alert_rule(rule_id: str) -> bool:
    rules = _load_rules()
    kept = [r for r in rules if r["id"] != rule_id]
    if len(kept) == len(rules):
        return False
    _save_rules(kept)
    return True


def evaluate_all_alerts() -> dict[str, Any]:
    """Evaluate all custom rules + cached Omni-ML/Fluid/Watchlist state against live NSE prices."""
    rules = _load_rules()

    # Load cached intelligence engines (instant SQLite reads, zero slow recompute)
    omni_state = get_portfolio_state("omni_ml_latest_v1") or {}
    omni_map = {str(x["symbol"]).upper(): x for x in (omni_state.get("items") or [])}

    fluid_state = get_portfolio_state("fluid_dynamics_v1") or {}
    fluid_map = {str(x["symbol"]).upper(): x for x in (fluid_state.get("stocks") or [])}

    wl_items = get_portfolio_state("swing_watchlist_v1") or []
    wl_open_syms = {
        re.sub(r"-(BE|BZ|SM|BL|IL)$", "", str(it["symbol"]).upper())
        for it in wl_items
        if isinstance(it, dict) and it.get("status") != "closed"
    }

    rule_syms = {r["symbol"].upper() for r in rules if r.get("enabled", True)}
    fetch_syms = sorted(rule_syms | wl_open_syms)

    # Single fast batch live price fetch
    live_map: dict[str, tuple[float, float]] = {}  # sym -> (live_price, chg_1d_pct)
    if fetch_syms:
        yf_syms = [f"{s}.NS" for s in fetch_syms]
        try:
            df = yf.download(
                tickers=yf_syms if len(yf_syms) > 1 else yf_syms[0],
                period="5d",
                group_by="ticker",
                auto_adjust=True,
                threads=True,
                progress=False,
            )
            for sym, yfs in zip(fetch_syms, yf_syms):
                sub = _extract_symbol_df(df, yfs, single_ticker=(len(yf_syms) == 1))
                if sub is not None and len(sub) >= 1:
                    c = sub["Close"].dropna()
                    if len(c) >= 1:
                        p = _safe_float(c.iloc[-1])
                        prev = _safe_float(c.iloc[-2], p) if len(c) >= 2 else p
                        chg = round(((p - prev) / prev) * 100.0, 2) if prev > 0 else 0.0
                        if p > 0:
                            live_map[sym] = (round(p, 2), chg)
        except Exception as exc:
            logger.warning("Alert live price batch error: %s", exc)

        # Fallback fast_info lookup for any rule symbol missing from batch download
        for sym in fetch_syms:
            if sym not in live_map:
                try:
                    fi = yf.Ticker(f"{sym}.NS").fast_info
                    lp = _safe_float(fi.get("lastPrice"))
                    pc = _safe_float(fi.get("previousClose"), lp)
                    if lp > 0:
                        chg = round(((lp - pc) / pc) * 100.0, 2) if pc > 0 else 0.0
                        live_map[sym] = (round(lp, 2), chg)
                except Exception:
                    pass

    evaluated_rules: list[dict[str, Any]] = []
    triggered: list[dict[str, Any]] = []

    for r in rules:
        sym = r["symbol"].upper()
        rtype = r["rule_type"]
        thr = float(r.get("threshold") or 0.0)
        enabled = bool(r.get("enabled", True))
        ack = bool(r.get("acknowledged", False))

        om = omni_map.get(sym, {})
        fl = fluid_map.get(sym, {})
        live_p, chg_1d = live_map.get(sym, (float(om.get("price") or fl.get("price") or 0.0), float(om.get("change_1d_pct") or 0.0)))
        rsi14 = float(om.get("rsi14") or 50.0)
        venturi = float(fl.get("venturi_score") or 0.0)
        omni_prob = float(om.get("omni_win_prob_pct") or 0.0)

        is_triggered = False
        current_value = live_p
        distance_label = "—"
        distance_pct: Optional[float] = None

        if enabled:
            if rtype == "price_above" and live_p > 0:
                is_triggered = live_p >= thr
                distance_pct = round(((thr - live_p) / live_p) * 100.0, 2)
                distance_label = "TRIGGERED" if is_triggered else f"{distance_pct:+.1f}% to trigger"
            elif rtype == "price_below" and live_p > 0:
                is_triggered = live_p <= thr
                distance_pct = round(((thr - live_p) / live_p) * 100.0, 2)
                distance_label = "TRIGGERED" if is_triggered else f"{abs(distance_pct):.1f}% cushion"
            elif rtype == "pct_drop_day":
                current_value = chg_1d
                target_drop = -abs(thr)
                is_triggered = chg_1d <= target_drop
                distance_label = "TRIGGERED" if is_triggered else f"Now {chg_1d:+.2f}%"
            elif rtype == "rsi_oversold":
                current_value = round(rsi14, 1)
                is_triggered = rsi14 > 0 and rsi14 <= thr
                distance_label = "TRIGGERED" if is_triggered else f"RSI {rsi14:.1f}"
            elif rtype == "rsi_overbought":
                current_value = round(rsi14, 1)
                is_triggered = rsi14 >= thr
                distance_label = "TRIGGERED" if is_triggered else f"RSI {rsi14:.1f}"
            elif rtype == "venturi_squeeze":
                current_value = round(venturi, 1)
                is_triggered = venturi >= thr and bool(fl.get("above_sma50", False))
                distance_label = "TRIGGERED" if is_triggered else f"Venturi {venturi:.0f}"
            elif rtype == "omni_strong_buy":
                current_value = round(omni_prob, 1)
                is_triggered = omni_prob >= thr
                distance_label = "TRIGGERED" if is_triggered else f"Omni {omni_prob:.1f}%"

        row = {
            **r,
            "rule_label": VALID_RULE_TYPES.get(rtype, rtype),
            "live_price": live_p,
            "change_1d_pct": chg_1d,
            "current_value": current_value,
            "distance_pct": distance_pct,
            "distance_label": distance_label,
            "triggered": is_triggered,
        }
        evaluated_rules.append(row)

        if is_triggered and not ack:
            triggered.append({
                "id": r["id"],
                "source": "custom_rule",
                "symbol": sym,
                "severity": r.get("severity", "opportunity"),
                "title": f"{sym}: {VALID_RULE_TYPES.get(rtype, rtype)} ({thr:g})",
                "detail": r.get("note") or f"Live {live_p} crossed threshold {thr}",
                "live_price": live_p,
                "change_1d_pct": chg_1d,
                "can_ack": True,
            })

    # Auto-Detected Setup Alerts from Watchlist, Fluid Dynamics & Omni-ML
    auto_alerts: list[dict[str, Any]] = []

    # A. Watchlist SL / Target / Entry Zone triggers
    for it in wl_items:
        if not isinstance(it, dict) or it.get("status") == "closed":
            continue
        sym = re.sub(r"-(BE|BZ|SM|BL|IL)$", "", str(it["symbol"]).upper())
        if sym not in live_map:
            continue
        live_p, chg_1d = live_map[sym]
        entry = float(it.get("entry_price") or 0)
        sl = float(it.get("stop_loss") or 0)
        tgt = float(it.get("target_price") or 0)
        status = it.get("status", "watching")
        if live_p <= 0:
            continue
        if status == "active":
            if sl > 0 and live_p <= sl:
                auto_alerts.append({
                    "id": f"auto-wl-sl-{sym}",
                    "source": "watchlist",
                    "symbol": sym,
                    "severity": "critical",
                    "title": f"{sym}: Active Stop-Loss Breached (₹{live_p} ≤ ₹{sl})",
                    "detail": f"Active swing trade breached SL ₹{sl}. Review exit / hedge.",
                    "live_price": live_p,
                    "change_1d_pct": chg_1d,
                    "can_ack": False,
                })
            elif tgt > 0 and live_p >= tgt:
                auto_alerts.append({
                    "id": f"auto-wl-tgt-{sym}",
                    "source": "watchlist",
                    "symbol": sym,
                    "severity": "opportunity",
                    "title": f"{sym}: Active Target Hit (₹{live_p} ≥ ₹{tgt})",
                    "detail": f"Target ₹{tgt} reached — book profits or trail stop-loss.",
                    "live_price": live_p,
                    "change_1d_pct": chg_1d,
                    "can_ack": False,
                })
        elif status == "watching" and entry > 0:
            dist = abs((live_p - entry) / entry) * 100.0
            if dist <= 1.2:
                auto_alerts.append({
                    "id": f"auto-wl-entry-{sym}",
                    "source": "watchlist",
                    "symbol": sym,
                    "severity": "opportunity",
                    "title": f"{sym}: In Watchlist Entry Zone (₹{live_p} vs ₹{entry})",
                    "detail": f"Within {dist:.1f}% of planned entry ₹{entry} (SL ₹{sl} · Tgt ₹{tgt}).",
                    "live_price": live_p,
                    "change_1d_pct": chg_1d,
                    "can_ack": False,
                })

    # B. Top Fluid Dynamics Venturi Breakouts (high-conviction coiled breakouts)
    for fl in (fluid_state.get("stocks") or []):
        if fl.get("fluid_verdict") == "Venturi Breakout" and float(fl.get("fluid_score") or 0) >= 85.0:
            sym = str(fl["symbol"]).upper()
            auto_alerts.append({
                "id": f"auto-venturi-{sym}",
                "source": "fluid_dynamics",
                "symbol": sym,
                "severity": "opportunity",
                "title": f"{sym}: Venturi Nozzle Breakout (Fluid {fl['fluid_score']:.0f} · Pe {fl['peclet']:+.2f})",
                "detail": f"{'Held' if fl.get('owned') else 'New'} · Venturi {fl['venturi_score']:.0f}/100 · μ={fl['viscosity_score']:.0f} · 20D Cone {fl['fp_band_low_pct']}% to +{fl['fp_band_high_pct']}%",
                "live_price": float(fl.get("price") or 0),
                "change_1d_pct": float(fl.get("chg_1d_pct") or 0),
                "can_ack": False,
            })

    # C. Owned Portfolio Swing Stop-Loss Proximity / Breach Alerts (from Omni-ML live candles)
    for om in (omni_state.get("items") or []):
        if not om.get("is_owned"):
            continue
        sym = str(om["symbol"]).upper()
        px = float(om.get("price") or 0)
        sl = float(om.get("stop_loss") or 0)
        if px > 0 and sl > 0 and px <= sl * 1.005 and float(om.get("omni_win_prob_pct") or 50) <= 46.0:
            auto_alerts.append({
                "id": f"auto-pf-sl-{sym}",
                "source": "portfolio_guard",
                "symbol": sym,
                "severity": "critical",
                "title": f"{sym}: Portfolio Swing Support Alert (₹{px} vs SL ₹{sl})",
                "detail": f"Held stock testing swing floor with Omni-ML {om.get('omni_win_prob_pct')}% ({om.get('action_verdict')}).",
                "live_price": px,
                "change_1d_pct": float(om.get("change_1d_pct") or 0),
                "can_ack": False,
            })

    # Sort: critical first, then opportunity, then info; cap auto_alerts cleanly
    # D. Overnight global echo: held stocks with a meaningful, historically reliable predicted gap
    echo_state = get_portfolio_state("global_echo_v1") or {}
    for row in (echo_state.get("portfolio_gaps") or []):
        g = float(row.get("predicted_gap_pct") or 0)
        if abs(g) >= 1.2 and float(row.get("oos_sign_hit_pct") or 0) >= 58.0:
            drv = ", ".join(f"{e['driver']} {e['contrib_pct']:+.1f}%" for e in (row.get("drivers_explain") or [])[:2])
            auto_alerts.append({
                "id": f"auto-echo-{row['symbol']}",
                "source": "global_echo",
                "symbol": row["symbol"],
                "severity": "critical" if g <= -1.2 else "opportunity",
                "title": f"{row['symbol']}: Overnight cues imply {g:+.1f}% open",
                "detail": f"Drivers: {drv or 'broad global move'} · historical sign hit {row.get('oos_sign_hit_pct')}%",
                "live_price": float(row.get("last_close") or 0),
                "change_1d_pct": 0.0,
                "can_ack": False,
            })

    # E. Investment Committee: holdings it votes to Exit
    review_state = get_portfolio_state("committee_review_v1") or {}
    for r in (review_state.get("holdings") or []):
        if r.get("verdict") == "Exit":
            auto_alerts.append({
                "id": f"auto-committee-exit-{r['symbol']}",
                "source": "committee",
                "symbol": r["symbol"],
                "severity": "critical",
                "title": f"{r['symbol']}: Committee votes EXIT (composite {r['composite']:.0f})",
                "detail": r.get("memo", "")[:220],
                "live_price": float(r.get("price") or 0),
                "change_1d_pct": 0.0,
                "can_ack": False,
            })

    # Sort: critical first, then opportunity, then info; cap auto_alerts cleanly
    sev_order = {"critical": 0, "opportunity": 1, "info": 2}
    auto_sorted = sorted(auto_alerts, key=lambda x: sev_order.get(x["severity"], 9))[:16]
    all_triggered = sorted(triggered + auto_sorted, key=lambda x: (sev_order.get(x["severity"], 9), 0 if x["source"] == "custom_rule" else 1))
    evaluated_rules.sort(key=lambda x: (0 if (x["triggered"] and not x["acknowledged"]) else 1, 0 if x["enabled"] else 1, x["symbol"]))

    return {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "rule_types": VALID_RULE_TYPES,
        "triggered": all_triggered,
        "rules": evaluated_rules,
        "counts": {
            "total_triggered": len(all_triggered),
            "custom_triggered": len(triggered),
            "critical": sum(1 for x in all_triggered if x["severity"] == "critical"),
            "opportunity": sum(1 for x in all_triggered if x["severity"] == "opportunity"),
            "active_rules": sum(1 for r in evaluated_rules if r.get("enabled", True)),
            "total_rules": len(evaluated_rules),
        },
    }
