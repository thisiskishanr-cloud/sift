"""Deterministic portfolio valuation, risk limits enforcement, and stress testing."""

import math
import sqlite3
import uuid
from datetime import UTC, datetime
from typing import Any

import numpy as np

from app.core.config import get_settings
from app.security.audit import record_audit_event
from app.security.guardrails import build_guardrail_metadata


class RiskConstraintError(ValueError):
    """Raised when a proposed trade violates portfolio risk limits."""


def get_or_create_default_account(conn: sqlite3.Connection) -> sqlite3.Row:
    """Return the active paper portfolio account or initialize a default one."""
    row = conn.execute("SELECT * FROM portfolio_accounts ORDER BY created_at ASC LIMIT 1").fetchone()
    if row:
        return row
    settings = get_settings()
    account_id = "acct_default"
    conn.execute(
        """
        INSERT INTO portfolio_accounts
        (account_id, name, initial_capital, cash_balance, max_position_weight, max_sector_weight, max_drawdown_pct)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            account_id,
            "SIFT Paper Desk",
            settings.default_capital,
            settings.default_capital,
            settings.max_position_weight,
            settings.max_sector_weight,
            settings.max_drawdown_pct,
        ),
    )
    conn.execute(
        """
        INSERT INTO portfolio_snapshots (account_id, snapshot_date, total_value, cash_balance, invested_value, drawdown_pct)
        VALUES (?, ?, ?, ?, 0.0, 0.0)
        """,
        (account_id, datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), settings.default_capital, settings.default_capital),
    )
    return conn.execute("SELECT * FROM portfolio_accounts WHERE account_id = ?", (account_id,)).fetchone()


def reset_or_configure_account(
    conn: sqlite3.Connection,
    name: str,
    initial_capital: float,
    max_position_weight: float,
    max_sector_weight: float,
    max_drawdown_pct: float,
) -> dict[str, Any]:
    """Create or safely reconfigure a paper account without discarding its history."""
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    account = conn.execute(
        "SELECT * FROM portfolio_accounts ORDER BY created_at ASC LIMIT 1"
    ).fetchone()
    if account is None:
        account_id = f"acct_{uuid.uuid4().hex[:8]}"
        conn.execute(
            """
            INSERT INTO portfolio_accounts
            (account_id, name, initial_capital, cash_balance, max_position_weight,
             max_sector_weight, max_drawdown_pct, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                account_id,
                name,
                initial_capital,
                initial_capital,
                max_position_weight,
                max_sector_weight,
                max_drawdown_pct,
                now,
                now,
            ),
        )
        conn.execute(
            """
            INSERT INTO portfolio_snapshots (
                account_id, snapshot_date, total_value, cash_balance, invested_value, drawdown_pct
            ) VALUES (?, ?, ?, ?, 0.0, 0.0)
            """,
            (account_id, now, initial_capital, initial_capital),
        )
    else:
        account_id = account["account_id"]
        has_positions = conn.execute(
            "SELECT 1 FROM portfolio_positions WHERE account_id = ? LIMIT 1",
            (account_id,),
        ).fetchone() is not None
        snapshot_count = conn.execute(
            "SELECT COUNT(*) AS count FROM portfolio_snapshots WHERE account_id = ?",
            (account_id,),
        ).fetchone()["count"]
        has_history = has_positions or int(snapshot_count) > 1
        if has_history and initial_capital != float(account["initial_capital"]):
            raise RiskConstraintError(
                "Initial capital cannot be changed after trades have been recorded; "
                "existing portfolio history was preserved."
            )

        conn.execute(
            """
            UPDATE portfolio_accounts
            SET name = ?, max_position_weight = ?, max_sector_weight = ?,
                max_drawdown_pct = ?, updated_at = ?
            WHERE account_id = ?
            """,
            (
                name,
                max_position_weight,
                max_sector_weight,
                max_drawdown_pct,
                now,
                account_id,
            ),
        )
        if not has_history and initial_capital != float(account["initial_capital"]):
            conn.execute(
                """
                UPDATE portfolio_accounts
                SET initial_capital = ?, cash_balance = ?
                WHERE account_id = ?
                """,
                (initial_capital, initial_capital, account_id),
            )
            conn.execute(
                """
                UPDATE portfolio_snapshots
                SET snapshot_date = ?, total_value = ?, cash_balance = ?,
                    invested_value = 0.0, drawdown_pct = 0.0
                WHERE account_id = ?
                """,
                (now, initial_capital, initial_capital, account_id),
            )

    record_audit_event(
        conn,
        event_type="portfolio_configured",
        resource_type="portfolio",
        resource_id=account_id,
        details={
            "initial_capital": initial_capital,
            "max_position_weight": max_position_weight,
            "portfolio_history_preserved": account is not None,
        },
    )
    return get_portfolio_summary(conn)


def _latest_company_price(conn: sqlite3.Connection, company_id: str) -> float | None:
    row = conn.execute(
        """
        SELECT close_price FROM market_records
        WHERE company_id = ?
        ORDER BY trade_date DESC LIMIT 1
        """,
        (company_id,),
    ).fetchone()
    return float(row["close_price"]) if row else None


def execute_paper_trade(
    conn: sqlite3.Connection,
    company_id: str,
    action: str,
    quantity: float,
    price_override: float | None = None,
) -> dict[str, Any]:
    """Validate and execute a simulated paper trade under strict backend risk limits."""
    acct = get_or_create_default_account(conn)
    comp = conn.execute("SELECT * FROM companies WHERE company_id = ?", (company_id,)).fetchone()
    if not comp:
        raise ValueError(f"Company '{company_id}' not found in dataset.")

    market_price = _latest_company_price(conn, company_id)
    price = price_override if price_override is not None else market_price
    if price is None or price <= 0:
        raise ValueError(f"No valid market price available for '{company_id}'.")

    positions = conn.execute(
        "SELECT * FROM portfolio_positions WHERE account_id = ?", (acct["account_id"],)
    ).fetchall()
    pos_map = {p["company_id"]: dict(p) for p in positions}

    # Refresh current prices
    invested_value = 0.0
    for cid, p in pos_map.items():
        latest = _latest_company_price(conn, cid)
        if latest:
            p["current_price"] = latest
        invested_value += p["quantity"] * p["current_price"]

    total_value = float(acct["cash_balance"]) + invested_value
    trade_value = quantity * price

    # Check drawdown breach before allowing new risk-increasing buys
    peak_row = conn.execute(
        "SELECT COALESCE(MAX(total_value), ?) AS peak FROM portfolio_snapshots WHERE account_id = ?",
        (acct["initial_capital"], acct["account_id"]),
    ).fetchone()
    peak_val = max(float(peak_row["peak"]), float(acct["initial_capital"]))
    current_drawdown = max(0.0, (peak_val - total_value) / peak_val) if peak_val > 0 else 0.0

    if action == "buy":
        if current_drawdown >= float(acct["max_drawdown_pct"]):
            raise RiskConstraintError(
                f"Drawdown limit breached ({current_drawdown:.2%} >= {float(acct['max_drawdown_pct']):.2%}). New buy orders blocked."
            )
        if trade_value > float(acct["cash_balance"]):
            raise RiskConstraintError(
                f"Insufficient cash: trade requires {trade_value:,.2f}, available {float(acct['cash_balance']):,.2f}."
            )

        existing_qty = pos_map[company_id]["quantity"] if company_id in pos_map else 0.0
        new_pos_value = (existing_qty + quantity) * price
        new_pos_weight = new_pos_value / total_value if total_value > 0 else 1.0
        if new_pos_weight > float(acct["max_position_weight"]):
            raise RiskConstraintError(
                f"Position limit exceeded: {company_id} weight would be {new_pos_weight:.2%} (limit {float(acct['max_position_weight']):.2%})."
            )

        sector = comp["sector"]
        sector_value = new_pos_value
        for cid, p in pos_map.items():
            if cid != company_id and p["sector"] == sector:
                sector_value += p["quantity"] * p["current_price"]
        new_sector_weight = sector_value / total_value if total_value > 0 else 1.0
        if new_sector_weight > float(acct["max_sector_weight"]):
            raise RiskConstraintError(
                f"Sector limit exceeded for '{sector}': weight would be {new_sector_weight:.2%} (limit {float(acct['max_sector_weight']):.2%})."
            )

        new_cash = float(acct["cash_balance"]) - trade_value
        if company_id in pos_map:
            old_qty = pos_map[company_id]["quantity"]
            old_cost = pos_map[company_id]["avg_cost"]
            new_qty = old_qty + quantity
            new_avg = ((old_qty * old_cost) + trade_value) / new_qty
            conn.execute(
                """
                UPDATE portfolio_positions
                SET quantity = ?, avg_cost = ?, current_price = ?, updated_at = datetime('now')
                WHERE account_id = ? AND company_id = ?
                """,
                (new_qty, new_avg, price, acct["account_id"], company_id),
            )
        else:
            conn.execute(
                """
                INSERT INTO portfolio_positions
                (position_id, account_id, company_id, sector, quantity, avg_cost, current_price)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (f"pos_{uuid.uuid4().hex[:10]}", acct["account_id"], company_id, sector, quantity, price, price),
            )
        conn.execute(
            "UPDATE portfolio_accounts SET cash_balance = ?, updated_at = datetime('now') WHERE account_id = ?",
            (new_cash, acct["account_id"]),
        )

    elif action == "sell":
        if company_id not in pos_map or pos_map[company_id]["quantity"] < quantity:
            held = pos_map[company_id]["quantity"] if company_id in pos_map else 0.0
            raise RiskConstraintError(f"Cannot sell {quantity} of {company_id}; held quantity is {held}.")
        new_qty = pos_map[company_id]["quantity"] - quantity
        new_cash = float(acct["cash_balance"]) + trade_value
        if new_qty <= 1e-9:
            conn.execute(
                "DELETE FROM portfolio_positions WHERE account_id = ? AND company_id = ?",
                (acct["account_id"], company_id),
            )
        else:
            conn.execute(
                "UPDATE portfolio_positions SET quantity = ?, current_price = ?, updated_at = datetime('now') WHERE account_id = ? AND company_id = ?",
                (new_qty, price, acct["account_id"], company_id),
            )
        conn.execute(
            "UPDATE portfolio_accounts SET cash_balance = ?, updated_at = datetime('now') WHERE account_id = ?",
            (new_cash, acct["account_id"]),
        )
    else:
        raise ValueError(f"Unsupported trade action: {action}")

    # Record snapshot
    summary = get_portfolio_summary(conn)
    conn.execute(
        """
        INSERT INTO portfolio_snapshots (account_id, snapshot_date, total_value, cash_balance, invested_value, drawdown_pct)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            acct["account_id"],
            datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            summary["total_value"],
            summary["cash_balance"],
            summary["invested_value"],
            summary["current_drawdown_pct"],
        ),
    )
    record_audit_event(
        conn,
        event_type="paper_trade_executed",
        resource_type="portfolio",
        resource_id=acct["account_id"],
        details={"company_id": company_id, "action": action, "quantity": quantity, "price": price},
    )
    return get_portfolio_summary(conn)


def get_portfolio_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    """Compute deterministic portfolio valuation, weights, sector exposure, and risk metrics."""
    acct = get_or_create_default_account(conn)
    rows = conn.execute(
        "SELECT * FROM portfolio_positions WHERE account_id = ? ORDER BY company_id ASC",
        (acct["account_id"],),
    ).fetchall()

    positions: list[dict[str, Any]] = []
    invested_value = 0.0
    sector_totals: dict[str, float] = {}

    for r in rows:
        latest = _latest_company_price(conn, r["company_id"]) or float(r["current_price"])
        mv = float(r["quantity"]) * latest
        cost_basis = float(r["quantity"]) * float(r["avg_cost"])
        pnl = mv - cost_basis
        invested_value += mv
        sector_totals[r["sector"]] = sector_totals.get(r["sector"], 0.0) + mv
        positions.append(
            {
                "position_id": r["position_id"],
                "company_id": r["company_id"],
                "sector": r["sector"],
                "quantity": float(r["quantity"]),
                "avg_cost": round(float(r["avg_cost"]), 4),
                "current_price": round(latest, 4),
                "market_value": round(mv, 2),
                "unrealized_pnl": round(pnl, 2),
                "unrealized_pnl_pct": round(pnl / cost_basis, 4) if cost_basis > 0 else 0.0,
            }
        )

    cash_balance = float(acct["cash_balance"])
    total_value = cash_balance + invested_value
    initial_cap = float(acct["initial_capital"])
    total_return_pct = (total_value - initial_cap) / initial_cap if initial_cap > 0 else 0.0

    for p in positions:
        p["weight"] = round(p["market_value"] / total_value, 4) if total_value > 0 else 0.0

    sector_exposure = [
        {
            "sector": sec,
            "market_value": round(val, 2),
            "weight": round(val / total_value, 4) if total_value > 0 else 0.0,
        }
        for sec, val in sorted(sector_totals.items())
    ]

    snapshots = [
        dict(s)
        for s in conn.execute(
            "SELECT snapshot_date, total_value, cash_balance, invested_value, drawdown_pct FROM portfolio_snapshots WHERE account_id = ? ORDER BY snapshot_id ASC",
            (acct["account_id"],),
        ).fetchall()
    ]

    # Peak & drawdown
    peak = initial_cap
    max_drawdown = 0.0
    for s in snapshots:
        peak = max(peak, s["total_value"])
        dd = (peak - s["total_value"]) / peak if peak > 0 else 0.0
        max_drawdown = max(max_drawdown, dd)
    peak = max(peak, total_value)
    current_drawdown = max(0.0, (peak - total_value) / peak) if peak > 0 else 0.0
    max_drawdown = max(max_drawdown, current_drawdown)

    # Volatility & Sharpe only when >= 5 snapshot returns exist
    volatility_annualized: float | None = None
    sharpe_ratio: float | None = None
    if len(snapshots) >= 6:
        vals = np.array([s["total_value"] for s in snapshots], dtype=float)
        rets = np.diff(vals) / np.where(vals[:-1] > 0, vals[:-1], 1.0)
        if len(rets) >= 5:
            std = float(np.std(rets, ddof=1))
            if std > 0:
                volatility_annualized = round(std * math.sqrt(252), 4)
                mean_ret = float(np.mean(rets))
                sharpe_ratio = round((mean_ret * 252) / (std * math.sqrt(252)), 4)

    warnings: list[str] = []
    if current_drawdown >= float(acct["max_drawdown_pct"]) * 0.8:
        warnings.append(f"Portfolio drawdown ({current_drawdown:.2%}) is approaching or exceeding limit ({float(acct['max_drawdown_pct']):.2%}).")
    for p in positions:
        if p["weight"] > float(acct["max_position_weight"]):
            warnings.append(f"Position {p['company_id']} weight ({p['weight']:.2%}) exceeds limit ({float(acct['max_position_weight']):.2%}).")
    for sec in sector_exposure:
        if sec["weight"] > float(acct["max_sector_weight"]):
            warnings.append(f"Sector {sec['sector']} weight ({sec['weight']:.2%}) exceeds limit ({float(acct['max_sector_weight']):.2%}).")

    # Stress tests
    stress_scenarios = [
        {
            "scenario": "Broad Market Shock (-10%)",
            "estimated_impact": round(-0.10 * invested_value, 2),
            "post_shock_value": round(total_value - 0.10 * invested_value, 2),
        },
        {
            "scenario": "Severe Market Drawdown (-20%)",
            "estimated_impact": round(-0.20 * invested_value, 2),
            "post_shock_value": round(total_value - 0.20 * invested_value, 2),
        },
        {
            "scenario": "Largest Sector Shock (-15%)",
            "estimated_impact": round(-0.15 * max((s["market_value"] for s in sector_exposure), default=0.0), 2),
            "post_shock_value": round(total_value - 0.15 * max((s["market_value"] for s in sector_exposure), default=0.0), 2),
        },
    ]

    return {
        "account_id": acct["account_id"],
        "name": acct["name"],
        "initial_capital": round(initial_cap, 2),
        "cash_balance": round(cash_balance, 2),
        "cash_weight": round(cash_balance / total_value, 4) if total_value > 0 else 1.0,
        "invested_value": round(invested_value, 2),
        "total_value": round(total_value, 2),
        "total_return_pct": round(total_return_pct, 4),
        "current_drawdown_pct": round(current_drawdown, 4),
        "max_drawdown_pct": round(max_drawdown, 4),
        "volatility_annualized": volatility_annualized,
        "sharpe_ratio": sharpe_ratio,
        "limits": {
            "max_position_weight": float(acct["max_position_weight"]),
            "max_sector_weight": float(acct["max_sector_weight"]),
            "max_drawdown_pct": float(acct["max_drawdown_pct"]),
        },
        "positions": positions,
        "sector_exposure": sector_exposure,
        "snapshots": snapshots,
        "warnings": warnings,
        "stress_scenarios": stress_scenarios,
        "guardrails": build_guardrail_metadata(get_settings().strict_dataset_only),
    }
