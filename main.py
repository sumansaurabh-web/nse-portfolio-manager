from datetime import datetime
from agent_system.data_fetchers import get_nse500_universe
from agent_system.graph import app

def run_portfolio_job():
    """Wrapper function to execute the complete multi-agent workflow."""
    nse_500_tickers = get_nse500_universe()  # Adjust limit or remove for full 500
    
    initial_state = {
        "nse_universe": nse_500_tickers,
        "screened_stocks": [],
        "stock_metadata": {},
        "valuation_results": {},
        "macro_threats_detected": [],
        "risk_approved_stocks": [],
        "messages": []
    }
    
    print(f"\n=== [Scheduler Triggered] Starting Portfolio Pipeline at {datetime.now()} ===")
    final_state = app.invoke(initial_state)
    print("=== Pipeline Execution Complete & Saved/Emailed ===\n")

    print("\n=== Pipeline Execution Summary ===")
    print("Approved Investment Candidates:", final_state["risk_approved_stocks"])
    print("\nExecution History:")
    for log in final_state["messages"]:
            print(f" - {log}")

# 9. Run Execution Pipeline
if __name__ == "__main__":
    # Allows manual testing by running 'uv run main.py' directly
    run_portfolio_job()
    