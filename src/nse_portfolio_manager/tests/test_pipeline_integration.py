import os
import pytest
from unittest.mock import MagicMock,patch
from agent_system.graph import app
from agent_system.persistence import get_latest_portfolio_if_locked

@patch("agent_system.agents.llm")
def test_portfolio_pipeline_graph_execution(mock_llm,tmp_path):
    """
    Test the full refactored LangGraph workflow with state mocking 
    and path isolation for SQLite persistence.
    """
    # 1. Setup isolated temporary database path
    db_file = tmp_path / "test_portfolio.db"
    db_path = str(db_file)

    # 2. Mock the LLM instance response behavior
    mock_response = mock_llm.invoke.return_value
    mock_response.content = "Mocked LLM risk analysis success"
    

    # 3. Construct mocked initial state representing 
    # output coming from valuation analyst & data fetchers
    initial_state = {
        "nse_universe": ["PNBHOUSING", "BAJAJHLDNG", "GESHIP", "PETRONET", "TCS"],
        "sector_mapping": {
            "PNBHOUSING": "Financial Services",
            "BAJAJHLDNG": "Financial Services",
            "GESHIP": "Shipping / Transport",
            "PETRONET": "Energy / Utilities",
            "TCS": "Information Technology"
        },
        "valuation_results": {
            "PNBHOUSING": {"market_price": 500.0, "intrinsic_value": 800.0, "margin_of_safety": 37.5, "status": "Success"},
            "BAJAJHLDNG": {"market_price": 8000.0, "intrinsic_value": 11000.0, "margin_of_safety": 27.2, "status": "Success"},
            "GESHIP": {"market_price": 1000.0, "intrinsic_value": 1500.0, "margin_of_safety": 33.3, "status": "Success"},
            "PETRONET": {"market_price": 250.0, "intrinsic_value": 400.0, "margin_of_safety": 37.5, "status": "Success"},
            "TCS": {"market_price": 3500.0, "intrinsic_value": 3800.0, "margin_of_safety": 7.8, "status": "Success"}
        },
        "risk_approved_stocks": ["PNBHOUSING", "BAJAJHLDNG", "GESHIP", "PETRONET", "TCS"],
        "selected_portfolio_stocks": [],
        "db_path": db_path,
        "top_n": 4,
        "hysteresis_buffer_pct": 0.10,
        "max_per_sector": 3,
        "messages": []
    }
    
    # 4. Execute the compiled graph app
    final_state = app.invoke(initial_state)
    
    # 5. Assertions
    # Verify that selection correctly returned top 4 stocks
    assert "selected_portfolio_stocks" in final_state
    assert len(final_state["selected_portfolio_stocks"]) == 4
    
    # Verify persistence saved the portfolio to SQLite
    saved_run = get_latest_portfolio_if_locked(db_path=db_path, holding_days=7)
    assert saved_run["tickers"] == final_state["selected_portfolio_stocks"]
    assert len(saved_run["tickers"]) == 4
