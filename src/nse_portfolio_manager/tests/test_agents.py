import pytest
from unittest.mock import MagicMock, patch
from agent_system.agents import (
    evaluate_stock_risk,
    valuation_node,
    macro_news_agent_node,
    screener_node,
    risk_management_node
)
from agent_system.state import PortfolioState

def test_evaluate_stock_risk_financials():
    """Test that banks and financial institutions bypass standard D/E and ICR checks."""
    is_vetoed, reason = evaluate_stock_risk(sector="Financial Services", debt_to_equity=800.0, icr=0.5, beta=1.2)
    assert is_vetoed is False
    assert "Financial Institutional Standards" in reason

def test_evaluate_stock_risk_excessive_debt():
    """Test that non-financial companies exceeding sector D/E ceilings are vetoed."""
    is_vetoed, reason = evaluate_stock_risk(sector="Technology", debt_to_equity=350.0, icr=5.0, beta=1.0)
    assert is_vetoed is True
    assert "Excessive Debt-to-Equity" in reason

def test_evaluate_stock_risk_low_icr():
    """Test that companies with low Interest Coverage Ratios (ICR < 1.5) are vetoed."""
    is_vetoed, reason = evaluate_stock_risk(sector="Consumer Cyclical", debt_to_equity=100.0, icr=1.1, beta=1.0)
    assert is_vetoed is True
    assert "Interest Coverage Ratio is too low" in reason

def test_evaluate_stock_risk_high_beta():
    """Test that stocks with extreme market volatility beta (> 1.8) are vetoed."""
    is_vetoed, reason = evaluate_stock_risk(sector="Technology", debt_to_equity=50.0, icr=5.0, beta=2.1)
    assert is_vetoed is True
    assert "High Volatility Beta" in reason

@patch("agent_system.agents.llm")
def test_valuation_node(mock_llm):
    """Test valuation agent computes margin of safety correctly."""
    mock_response = MagicMock()
    mock_response.content = "3000"
    mock_llm.invoke.return_value = mock_response

    state: PortfolioState = {
        "nse_universe": ["TCS"],
        "screened_stocks": ["TCS"],
        "stock_metadata": {
            "TCS": {
                "market_price": 2000.0,
                "sector": "Technology",
                "pe_ratio": 25.0,
                "market_cap": 100_000_000_000,
                "beta": 0.9,
                "icr": 10.0,
                "total_debt": 1000,
                "debt_to_equity": 20.0
            }
        },
        "valuation_results": {},
        "macro_threats_detected": [],
        "risk_approved_stocks": [],
        "messages": []
    }

    output_state = valuation_node(state)
    valuations = output_state["valuation_results"]
    assert valuations["TCS"]["intrinsic_value"] == 3000.0
    assert valuations["TCS"]["margin_of_safety"] == 50.0

@patch("agent_system.agents.fetch_macro_headlines")
@patch("agent_system.agents.llm")
def test_macro_news_agent_node(mock_llm, mock_fetch_headlines):
    """Test macro news agent summarizes headlines successfully."""
    mock_fetch_headlines.return_value = ["RBI holds interest rates steady."]
    mock_response = MagicMock()
    mock_response.content = "Macro environment is highly stable with positive tailwinds."
    mock_llm.invoke.return_value = mock_response

    state: PortfolioState = {
        "nse_universe": [],
        "screened_stocks": [],
        "stock_metadata": {},
        "valuation_results": {},
        "macro_threats_detected": [],
        "risk_approved_stocks": [],
        "messages": []
    }

    output_state = macro_news_agent_node(state)
    assert len(output_state["macro_threats_detected"]) == 1
    assert "stable" in output_state["macro_threats_detected"][0]

def test_screener_node():
    """Test that screener_node processes the stock universe and updates state."""
    initial_state = {
        "nse_universe": ["RELIANCE.NS", "TCS.NS"],
        "screened_stocks": [],
        "messages": []
    }
    
    with patch("agent_system.data_fetchers.get_nse500_universe", return_value=["RELIANCE.NS", "TCS.NS"]), \
         patch("agent_system.data_fetchers.process_stock_fundamentals", return_value={"RELIANCE.NS": {"score": 85}}):
        
        updated_state = screener_node(initial_state)
        
        assert "screened_stocks" in updated_state
        assert "messages" in updated_state


def test_risk_management_node():
    """Test that risk_management_node applies financial checks (ICR, D/E, Margin of Safety) correctly."""
    state = {
        "valuation_results": {
            "RELIANCE.NS": {
                "ticker": "RELIANCE.NS",
                "margin_of_safety": 15.0,  # Must be >= 10.0
                "market_price": 2500.0,
                "intrinsic_value": 2940.0
            }
        },
        "stock_metadata": {
            "RELIANCE.NS": {
                "sector": "Energy",
                "debt_to_equity": 0.4,
                "icr": 4.5,
                "beta": 0.9
            }
        },
        "macro_threats_detected": [],
        "messages": []
    }
    
    # Mock the entire llm object and its invoke return value
    mock_llm = MagicMock()
    mock_response = MagicMock()
    mock_response.content = '{"status": "SAFE", "reason": "No severe macro threat"}'
    mock_llm.invoke.return_value = mock_response
    
    with patch("agent_system.agents.llm", mock_llm), \
         patch("agent_system.agents.evaluate_stock_risk", return_value=(False, "Healthy")):
        
        updated_state = risk_management_node(state)
        
        assert "risk_approved_stocks" in updated_state
        assert "RELIANCE.NS" in updated_state["risk_approved_stocks"]
