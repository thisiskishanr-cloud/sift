"""Pull live Indian NSE market data via yfinance, run 5-agent Gemini research, and export forecast/portfolio outputs."""

import asyncio
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.agents.orchestrator import execute_research_workflow
from app.core.config import get_settings
from app.database.connection import db_session, init_db
from app.portfolio.engine import execute_paper_trade, get_portfolio_summary
from app.services.yfinance_sync import sync_yfinance_nse

TARGET_RESEARCH_COMPANIES = ("RELIANCE", "TCS", "HDFCBANK", "SUNPHARMA", "ITC")


async def main() -> None:
    get_settings.cache_clear()
    settings = get_settings()
    init_db(settings.sqlite_path)
    print(f"Database: {settings.sqlite_path}")
    print(f"LLM configured: {settings.is_llm_configured} ({settings.llm_provider})")
    print(f"yfinance enabled: {settings.enable_dev_yfinance}")

    sync_res = sync_yfinance_nse(period="1y", include_indices=True)
    print(f"Indices synced: {sync_res['indices_synced']}")
    print(f"NSE stocks synced: {len(sync_res['companies_synced'])} (errors: {len(sync_res['errors'])})")
    for item in sync_res["companies_synced"]:
        print(f"  - {item['ticker']}: {item['bars']} bars, latest={item['latest_trade_date']} @ INR {item['latest_close']}")

    research_results = []
    with db_session() as conn:
        for idx, cid in enumerate(TARGET_RESEARCH_COMPANIES):
            if idx > 0:
                await asyncio.sleep(4.0)
            res = await execute_research_workflow(conn, company_id=cid, horizon_days=28, force_rerun=True)
            agents = conn.execute(
                "SELECT agent_name, status, ai_executed, confidence FROM agent_runs WHERE research_id = ?",
                (res["research_id"],),
            ).fetchall()
            claims = conn.execute(
                "SELECT verification_status FROM claims WHERE research_id = ?",
                (res["research_id"],),
            ).fetchall()
            verified_claims = sum(1 for c in claims if c["verification_status"] == "verified")
            fc = (
                conn.execute(
                    "SELECT forecast_id, prob_outperform, prob_neutral, prob_underperform, confidence, rationale FROM forecasts WHERE forecast_id = ?",
                    (res["forecast_id"],),
                ).fetchone()
                if res.get("forecast_id")
                else None
            )
            research_results.append(
                {
                    "company_id": cid,
                    "research_id": res["research_id"],
                    "forecast_status": res["forecast_status"],
                    "verified_claims": verified_claims,
                    "total_claims": len(claims),
                    "agents": [dict(a) for a in agents],
                    "forecast": dict(fc) if fc else None,
                }
            )
            print(
                f"Research {cid}: forecast={res['forecast_status']}, "
                f"ai_agents={sum(1 for a in agents if a['ai_executed'])}/{len(agents)}, "
                f"verified_claims={verified_claims}/{len(claims)}"
            )

        # Build risk-managed paper portfolio only if no positions exist yet
        pf_before = get_portfolio_summary(conn)
        if not pf_before["positions"]:
            # Allocate ~15% per researched NSE company with highest outperform probability (within 25% pos / 40% sector caps)
            ranked = sorted(
                [r for r in research_results if r["forecast"] is not None],
                key=lambda r: r["forecast"]["prob_outperform"],
                reverse=True,
            )
            for item in ranked[:5]:
                cid = item["company_id"]
                price_row = conn.execute(
                    "SELECT close_price FROM market_records WHERE company_id = ? ORDER BY trade_date DESC LIMIT 1",
                    (cid,),
                ).fetchone()
                if not price_row or price_row["close_price"] <= 0:
                    continue
                target_value = pf_before["initial_capital"] * 0.15
                qty = int(target_value // float(price_row["close_price"]))
                if qty >= 1:
                    execute_paper_trade(conn, company_id=cid, action="buy", quantity=qty)

        pf_final = get_portfolio_summary(conn)

        fc_rows = conn.execute(
            """
            SELECT f.forecast_id, f.version, f.company_id, f.research_id, f.forecast_date,
                   f.horizon_days, f.prob_outperform, f.prob_neutral, f.prob_underperform,
                   f.confidence, f.rationale, f.uncertainty_note, f.is_active
            FROM forecasts f
            WHERE f.is_active = 1
            ORDER BY f.prob_outperform DESC
            """
        ).fetchall()

    outputs_dir = ROOT_DIR / "outputs"
    outputs_dir.mkdir(parents=True, exist_ok=True)
    forecasts_payload = {
        "data_source": "Yahoo Finance (yfinance) — NSE .NS & ^NSEI/^BSESN/^NSEBANK",
        "generated_at": pf_final["snapshots"][-1]["snapshot_date"] if pf_final["snapshots"] else None,
        "active_forecasts": [dict(r) for r in fc_rows],
        "research_runs": research_results,
    }
    (outputs_dir / "forecasts.json").write_text(json.dumps(forecasts_payload, indent=2), encoding="utf-8")
    (outputs_dir / "paper_portfolio.json").write_text(json.dumps(pf_final, indent=2), encoding="utf-8")
    print(
        f"Exported outputs/forecasts.json ({len(fc_rows)} active forecasts) and "
        f"outputs/paper_portfolio.json (total_value=INR {pf_final['total_value']:,.2f}, positions={len(pf_final['positions'])})"
    )


if __name__ == "__main__":
    asyncio.run(main())
