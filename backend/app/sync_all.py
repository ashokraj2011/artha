"""One-Click 'Sync All Live' background orchestrator for Artha (NIFTY Swing Radar).

Refreshes all live market, portfolio, quant, time-series, CFA, buzz, master-rank, and
Omni-ML engines in a single fast (~15-25s) background job with granular progress updates.
"""

from __future__ import annotations

import logging
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

logger = logging.getLogger(__name__)


class SyncAllManager:
    def __init__(self) -> None:
        self._jobs: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def start_sync(self) -> dict[str, Any]:
        # If a sync job is already running, return it instead of starting duplicates
        with self._lock:
            for j in self._jobs.values():
                if j["status"] == "running":
                    return {"job_id": j["job_id"], "status": "running"}

        job_id = f"sync-{str(uuid.uuid4())[:8]}"
        state = {
            "job_id": job_id,
            "status": "running",
            "stage": "starting",
            "message": "Starting full live market & portfolio sync...",
            "percent": 4,
            "completed_steps": [],
            "started_at": datetime.now(timezone.utc).isoformat(),
            "finished_at": None,
            "elapsed_seconds": 0.0,
            "error": None,
        }
        with self._lock:
            self._jobs[job_id] = state

        t = threading.Thread(target=self._worker, args=(job_id,), daemon=True)
        t.start()
        return {"job_id": job_id, "status": "running"}

    def get_job(self, job_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            j = self._jobs.get(job_id)
            return dict(j) if j else None

    def _update(self, job_id: str, **kwargs: Any) -> None:
        with self._lock:
            if job_id in self._jobs:
                self._jobs[job_id].update(kwargs)

    def _worker(self, job_id: str) -> None:
        t0 = time.time()
        done: list[str] = []

        def _step(pct: int, stage: str, msg: str, fn) -> None:
            self._update(job_id, percent=pct, stage=stage, message=msg, completed_steps=list(done))
            try:
                fn()
                done.append(stage)
            except Exception as exc:
                logger.warning("Sync-All step '%s' warning: %s", stage, exc)
                done.append(f"{stage} (partial)")

        try:
            from .cfa import compute_portfolio_cfa_risk
            from .master_rank import compute_master_leaderboard
            from .omni_ml import compute_omni_ml_predictions
            from .quant_lab import compute_nifty100_quant_lab, compute_portfolio_quant_lab
            from .scanner import get_market_pulse
            from .sectors import get_sector_rotation
            from .sell_engine import compute_portfolio_sell_plan
            from .sentiment import get_market_buzz
            from .timeseries_lab import compute_timeseries_overview

            _step(10, "pulse", "1/7 · Refreshing live NIFTY 50 & India VIX pulse...", lambda: get_market_pulse(force_refresh=True))
            _step(24, "sectors", "2/7 · Refreshing NSE Sector Rotation & Leaders...", lambda: get_sector_rotation(force_refresh=True))
            _step(38, "buzz", "3/7 · Fetching live Dalal Street News & Buzz...", lambda: get_market_buzz(force_refresh=True))
            _step(52, "timeseries", "4/7 · Refreshing Time-Series Segments & Sectors Matrix...", lambda: compute_timeseries_overview(force_refresh=True))
            _step(66, "quant", "5/7 · Recomputing NIFTY 100 & Portfolio qtmath Quant Lab...", lambda: (compute_nifty100_quant_lab(force_refresh=True), compute_portfolio_quant_lab(force_refresh=True)))
            _step(80, "portfolio_risk", "6/7 · Refreshing CFA Portfolio Risk & AI Sell Plan...", lambda: (compute_portfolio_cfa_risk(force_refresh=True), compute_portfolio_sell_plan(force_refresh=True)))
            _step(92, "omni_ml", "7/7 · Syncing live candles across all portfolio holdings & computing Omni-ML + Master Rank...", lambda: (compute_omni_ml_predictions(force_refresh=True), compute_master_leaderboard()))

            elapsed = round(time.time() - t0, 1)
            self._update(
                job_id,
                status="completed",
                stage="done",
                percent=100,
                completed_steps=list(done),
                elapsed_seconds=elapsed,
                message=f"All 7 live engines & portfolio candles synced in {elapsed}s.",
                finished_at=datetime.now(timezone.utc).isoformat(),
            )
        except Exception as exc:
            logger.exception("Sync-All job %s failed", job_id)
            self._update(
                job_id,
                status="failed",
                stage="error",
                error=str(exc),
                elapsed_seconds=round(time.time() - t0, 1),
                message=f"Sync failed: {exc}",
                finished_at=datetime.now(timezone.utc).isoformat(),
            )


sync_all_manager = SyncAllManager()
