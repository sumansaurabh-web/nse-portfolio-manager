from datetime import datetime
from agent_system.data_fetchers import get_nse500_universe
from agent_system.graph import app
from agent_system.persistence import get_latest_portfolio_if_locked

def run_portfolio_job():
    """Wrapper function to execute the complete multi-agent workflow."""

    # 1. Check 7-day holding lock first
    lock_status = get_latest_portfolio_if_locked()
    if lock_status["locked"]:
        print(f"Holding locked! Active tickers: {lock_status['tickers']}")
        return lock_status["tickers"]
    
    nse_500_tickers = get_nse500_universe()  # Adjust limit or remove for full 500
    
    initial_state = {
        "nse_universe": nse_500_tickers,
        "screened_stocks": [],
        "stock_metadata": {},
        "valuation_results": {},
        "technical_results":{},
        "global_macro_snapshot": {},
        "macro_headlines": [],
        "macro_regime": "",
        "risk_approved_stocks": [],
        "selected_portfolio_stocks": [],
        "db_path": "portfolio_manager.db",
        "top_n": 20,
        "hysteresis_buffer_pct": 0.10,
        "max_per_sector":3,
        "messages": []
    }
    
    print(f"\n=== [Scheduler Triggered] Starting Portfolio Pipeline at {datetime.now()} ===")
    final_state = app.invoke(initial_state)
    print("=== Pipeline Execution Complete & Saved/Emailed ===\n")

    print("\n=== Pipeline Execution Summary ===")
    print("Approved Investment Candidates:", final_state["selected_portfolio_stocks"])
    print("\nExecution History:")
    for log in final_state["messages"]:
            print(f" - {log}")

# 9. Run Execution Pipeline
if __name__ == "__main__":
    # Allows manual testing by running 'uv run main.py' directly
    run_portfolio_job()
    