import json
import os
import sqlite3
import threading
import time
from typing import Any, Optional

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "cache.db")
_db_lock = threading.Lock()


def _get_conn() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _db_lock:
        conn = _get_conn()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS fundamentals_cache (
                    symbol TEXT PRIMARY KEY,
                    data_json TEXT NOT NULL,
                    updated_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS universe_cache (
                    universe_id TEXT PRIMARY KEY,
                    data_json TEXT NOT NULL,
                    updated_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS scan_history (
                    job_id TEXT PRIMARY KEY,
                    universe TEXT NOT NULL,
                    params_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    created_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS portfolio_state (
                    key TEXT PRIMARY KEY,
                    data_json TEXT NOT NULL,
                    updated_at REAL NOT NULL
                );
                """
            )
            conn.commit()
        finally:
            conn.close()


def get_cached_fundamental(symbol: str, ttl_seconds: int = 86400) -> Optional[dict[str, Any]]:
    with _db_lock:
        conn = _get_conn()
        try:
            row = conn.execute(
                "SELECT data_json, updated_at FROM fundamentals_cache WHERE symbol = ?",
                (symbol,),
            ).fetchone()
            if not row:
                return None
            if (time.time() - row["updated_at"]) > ttl_seconds:
                return None
            return json.loads(row["data_json"])
        finally:
            conn.close()


def set_cached_fundamental(symbol: str, data: dict[str, Any]) -> None:
    with _db_lock:
        conn = _get_conn()
        try:
            conn.execute(
                """
                INSERT INTO fundamentals_cache (symbol, data_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(symbol) DO UPDATE SET
                    data_json = excluded.data_json,
                    updated_at = excluded.updated_at
                """,
                (symbol, json.dumps(data), time.time()),
            )
            conn.commit()
        finally:
            conn.close()


def get_cached_universe(universe_id: str, ttl_seconds: int = 86400 * 7) -> Optional[list[dict[str, str]]]:
    with _db_lock:
        conn = _get_conn()
        try:
            row = conn.execute(
                "SELECT data_json, updated_at FROM universe_cache WHERE universe_id = ?",
                (universe_id,),
            ).fetchone()
            if not row:
                return None
            if (time.time() - row["updated_at"]) > ttl_seconds:
                return None
            return json.loads(row["data_json"])
        finally:
            conn.close()


def set_cached_universe(universe_id: str, items: list[dict[str, str]]) -> None:
    with _db_lock:
        conn = _get_conn()
        try:
            conn.execute(
                """
                INSERT INTO universe_cache (universe_id, data_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(universe_id) DO UPDATE SET
                    data_json = excluded.data_json,
                    updated_at = excluded.updated_at
                """,
                (universe_id, json.dumps(items), time.time()),
            )
            conn.commit()
        finally:
            conn.close()


def save_scan_result(job_id: str, universe: str, params: dict[str, Any], result: dict[str, Any]) -> None:
    with _db_lock:
        conn = _get_conn()
        try:
            conn.execute(
                """
                INSERT INTO scan_history (job_id, universe, params_json, result_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(job_id) DO UPDATE SET
                    result_json = excluded.result_json,
                    created_at = excluded.created_at
                """,
                (job_id, universe, json.dumps(params), json.dumps(result), time.time()),
            )
            # Keep last 20 scans
            conn.execute(
                """
                DELETE FROM scan_history WHERE job_id NOT IN (
                    SELECT job_id FROM scan_history ORDER BY created_at DESC LIMIT 20
                )
                """
            )
            conn.commit()
        finally:
            conn.close()


def get_latest_scan(universe: Optional[str] = None) -> Optional[dict[str, Any]]:
    with _db_lock:
        conn = _get_conn()
        try:
            if universe:
                row = conn.execute(
                    "SELECT result_json FROM scan_history WHERE universe = ? ORDER BY created_at DESC LIMIT 1",
                    (universe,),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT result_json FROM scan_history ORDER BY created_at DESC LIMIT 1"
                ).fetchone()
            if not row:
                return None
            return json.loads(row["result_json"])
        finally:
            conn.close()


def save_portfolio_state(key: str, data: Any) -> None:
    with _db_lock:
        conn = _get_conn()
        try:
            conn.execute(
                """
                INSERT INTO portfolio_state (key, data_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    data_json = excluded.data_json,
                    updated_at = excluded.updated_at
                """,
                (key, json.dumps(data), time.time()),
            )
            conn.commit()
        finally:
            conn.close()


def get_portfolio_state(key: str) -> Optional[Any]:
    with _db_lock:
        conn = _get_conn()
        try:
            row = conn.execute(
                "SELECT data_json FROM portfolio_state WHERE key = ?",
                (key,),
            ).fetchone()
            if not row:
                return None
            return json.loads(row["data_json"])
        finally:
            conn.close()
