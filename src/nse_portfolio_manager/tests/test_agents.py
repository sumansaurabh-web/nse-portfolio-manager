import pytest
from unittest.mock import MagicMock, patch
from agent_system.agents import (
    evaluate_stock_risk,
    valuation_node,
    macro_news_agent_node,
    screener_node,
    technical_analyst_node,
    risk_management_node
)
from agent_system.state import PortfolioState

from agent_system.data_fetchers import (
    process_stock_fundamentals,
    fetch_macro_headlines,
    fetch_technical_indicators
    )

def test_evaluate_stock_risk_financials():
    """Test that banks and financial institutions bypass standard D/E and ICR checks."""
    # Under BULLISH macro, min_crar is 14.0%. CRAR of 15.0% and Net NPA of 1.5% are safe.
    is_vetoed, reason = evaluate_stock_risk(
        macro_regime="BULLISH",
        sector="Financial Services",
        debt_to_equity=800.0,
        icr=0.5,
        beta=1.2,
        crar=15.0,
        net_npa=1.5
    )
    assert is_vetoed is False
    assert "SAFE (Financial Institutional Standards Applied)" in reason

def test_evaluate_stock_risk_excessive_debt():
    """Test that non-financial companies exceeding sector D/E ceilings are vetoed."""
    # Technology max D/E is 300.0%. D/E of 350.0% fails.
    is_vetoed, reason = evaluate_stock_risk(
        macro_regime="BULLISH",
        sector="Technology",
        debt_to_equity=350.0,
        icr=5.0,
        beta=1.0,
        crar=15.0,
        net_npa=1.5
    )
    assert is_vetoed is True
    assert "Excessive Debt-to-Equity" in reason

def test_evaluate_stock_risk_low_icr():
    """Test that companies with ICR below dynamic regime requirement (icr < 2.5 in BULLISH) are vetoed."""
    is_vetoed, reason = evaluate_stock_risk(
        macro_regime="BULLISH",
        sector="Consumer Cyclical",
        debt_to_equity=100.0,
        icr=1.1,
        beta=1.0,
        crar=15.0,
        net_npa=1.5
    )
    assert is_vetoed is True
    assert "Interest Coverage Ratio is too low" in reason

def test_evaluate_stock_risk_high_beta():
    """Test that stocks with extreme market volatility beta (> 1.8) are vetoed."""
    is_vetoed, reason = evaluate_stock_risk(
        macro_regime="BULLISH",
        sector="Technology",
        debt_to_equity=50.0,
        icr=5.0,
        beta=2.1,
        crar=15.0,
        net_npa=1.5
    )
    assert is_vetoed is True
    assert "High Volatility Beta" in reason

def test_evaluate_stock_risk_financials_low_crar_bearish():
    """Test that banks with CRAR < 18.0 in a BEARISH regime are vetoed."""
    is_vetoed, reason = evaluate_stock_risk(
        macro_regime="BEARISH",
        sector="Banking",
        debt_to_equity=0.0,
        icr=0.0,
        beta=1.0,
        crar=16.5,  # 16.5% passes BULLISH/NEUTRAL, but fails BEARISH (requires >= 18.0)
        net_npa=1.0
    )
    assert is_vetoed is True
    assert "Capital adequacy" in reason

def test_evaluate_stock_risk_financials_high_net_npa():
    """Test that banks with Net NPA > 2.5% are vetoed regardless of regime."""
    is_vetoed, reason = evaluate_stock_risk(
        macro_regime="BULLISH",
        sector="NBFC",
        debt_to_equity=0.0,
        icr=0.0,
        beta=1.0,
        crar=16.0,
        net_npa=3.2  # Fails > 2.5 threshold
    )
    assert is_vetoed is True
    assert "Net NPA" in reason

def test_evaluate_stock_risk_bearish_regime_tightened_icr():
    """Test that BEARISH regime tightens min_icr to 4.0."""
    # ICR of 3.2 passes in BULLISH (>= 2.5), but fails in BEARISH (requires >= 4.0)
    is_vetoed, reason = evaluate_stock_risk(
        macro_regime="BEARISH",
        sector="Industrial",
        debt_to_equity=200.0,
        icr=3.2,
        beta=1.0,
        crar=0.0,
        net_npa=0.0
    )
    assert is_vetoed is True
    assert "Interest Coverage Ratio is too low" in reason

def test_evaluate_stock_risk_default_sector_strict_de_limit():
    """Test that unlisted/default sectors (e.g. FMCG/Software) enforce strict 180% D/E max."""
    # Sector "FMCG" defaults to 180.0%. D/E of 210.0% fails.
    is_vetoed, reason = evaluate_stock_risk(
        macro_regime="NEUTRAL",
        sector="FMCG",
        debt_to_equity=210.0,
        icr=4.0,
        beta=1.0,
        crar=0.0,
        net_npa=0.0
    )
    assert is_vetoed is True
    assert "Excessive Debt-to-Equity" in reason

@patch("agent_system.agents.calculate_dcf_valuation")
def test_valuation_node(mock_calc_dcf):
    """Test the valuation analyst node using the mathematical DCF calculation."""
    mock_calc_dcf.return_value = {
        "market_price": 1000.0,
        "intrinsic_value": 1400.0,
        "margin_of_safety": 40.0,
        "status": "Success"
    }
    
    sample_state = {
        "nse_universe": ["TCS", "INFY"],
        "stock_metadata": {
            "TCS":{
                "market_price":1000.0,
                "shares_outstanding":3617615176,
                "net_income":4921000000000
            },
            "INFY":{
                "market_price":1000.0,
                "shares_outstanding":3617615176,
                "net_income":4921000000000
            }
        },
        "screened_stocks": ["TCS", "INFY"],
        "messages": []
    }
    
    result = valuation_node(sample_state)
    
    # Assertions
    assert "valuation_results" in result
    assert "TCS" in result["valuation_results"]
    assert "INFY" in result["valuation_results"]
    assert result["valuation_results"]["TCS"]["margin_of_safety"] == 40.0
    assert result["valuation_results"]["TCS"]["market_price"] == 1000.0
    assert len(result["messages"]) > len(sample_state["messages"])

def create_base_state() -> PortfolioState:
    """Helper to generate a fresh PortfolioState for testing."""
    return {
        "nse_universe": [],
        "sector_mapping": {},
        "valuation_results": {},
        "global_macro_snapshot": {},
        "macro_headlines": [],
        "macro_regime": "",
        "risk_approved_stocks": [],
        "selected_portfolio_stocks": [],
        "db_path": "test.db",
        "top_n": 2,
        "hysteresis_buffer_pct": 0.1,
        "max_per_sector": 3,
        "messages": []
    }


@patch("agent_system.agents.fetch_global_macro_indicators")
@patch("agent_system.agents.fetch_macro_headlines")
@patch("agent_system.agents.llm")
def test_macro_news_agent_node_bearish(mock_llm, mock_fetch_headlines, mock_fetch_macro):
    """Test macro news agent successfully parses an explicit BEARISH regime verdict."""
    mock_fetch_macro.return_value = {
        "crude_oil": {"price": 92.4, "change_pct": 3.5},
        "us_10y_yield": {"price": 4.85, "change_pct": 1.2},
        "dollar_index": {"price": 106.8, "change_pct": 0.8}
    }
    mock_fetch_headlines.return_value = ["Crude spikes past $90, threatening Indian inflation."]

    mock_response = MagicMock()
    mock_response.content = "REGIME: BEARISH\nRising crude oil prices and treasury yields create strong headwinds for Indian equities."
    mock_llm.invoke.return_value = mock_response

    state = create_base_state()
    output_state = macro_news_agent_node(state)

    assert output_state["macro_regime"] == "BEARISH"
    assert output_state["global_macro_snapshot"]["crude_oil"]["price"] == 92.4
    assert "REGIME: BEARISH" in output_state["messages"][0]


@patch("agent_system.agents.fetch_global_macro_indicators")
@patch("agent_system.agents.fetch_macro_headlines")
@patch("agent_system.agents.llm")
def test_macro_news_agent_node_neutral_explicit(mock_llm, mock_fetch_headlines, mock_fetch_macro):
    """Test macro news agent successfully parses an explicit NEUTRAL regime verdict."""
    mock_fetch_macro.return_value = {
        "crude_oil": {"price": 75.0, "change_pct": 0.1},
        "us_10y_yield": {"price": 4.20, "change_pct": 0.0},
        "dollar_index": {"price": 104.0, "change_pct": -0.1}
    }
    mock_fetch_headlines.return_value = ["Nifty consolidates in narrow range ahead of earnings."]

    mock_response = MagicMock()
    mock_response.content = "REGIME: NEUTRAL\nGlobal indicators are stable with minimal directionality."
    mock_llm.invoke.return_value = mock_response

    state = create_base_state()
    output_state = macro_news_agent_node(state)

    assert output_state["macro_regime"] == "NEUTRAL"


@patch("agent_system.agents.fetch_global_macro_indicators")
@patch("agent_system.agents.fetch_macro_headlines")
@patch("agent_system.agents.llm")
def test_macro_news_agent_node_neutral_fallback(mock_llm, mock_fetch_headlines, mock_fetch_macro):
    """Test macro news agent safely defaults to NEUTRAL when LLM output lacks explicit REGIME tags."""
    mock_fetch_macro.return_value = {"crude_oil": {"price": 78.0, "change_pct": 0.0}}
    mock_fetch_headlines.return_value = ["Market trades sideways."]

    # Unformatted LLM response without "REGIME:" prefix
    mock_response = MagicMock()
    mock_response.content = "The market environment appears balanced without clear triggers."
    mock_llm.invoke.return_value = mock_response

    state = create_base_state()
    output_state = macro_news_agent_node(state)

    assert output_state["macro_regime"] == "NEUTRAL"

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
    """Test that risk_management_node enforces Margin of Safety, financial checks, and LLM risk evaluation."""
    state = {
        "macro_regime": "BULLISH",
        "macro_headlines": [
            "RBI keeps repo rate unchanged.",
            "Energy sector sees strong domestic demand growth."
        ],
        "technical_results": {
            "RELIANCE.NS": {
                "ticker": "RELIANCE.NS",
                "margin_of_safety": 15.0,  # Passes >= 10.0 requirement
                "market_price": 2500.0,
                "intrinsic_value": 2940.0
            }
        },
        "stock_metadata": {
            "RELIANCE.NS": {
                "sector": "Energy",
                "debt_to_equity": 40.0,
                "icr": 4.5,
                "beta": 0.9,
                "capital_ratio": 0.0,
                "credit_loss_ratio": 0.0
            }
        },
        "messages": []
    }

    # Mock responses for sequential llm.invoke calls inside risk_management_node:
    # 1st call -> Headline summary prompt
    # 2nd call -> Stock threat evaluation prompt
    summary_response = MagicMock()
    summary_response.content = "Energy demand remains robust with stable monetary policy backdrop."

    threat_response = MagicMock()
    threat_response.content = '{"status": "SAFE", "reason": "No direct or severe threat to Reliance."}'

    mock_llm = MagicMock()
    mock_llm.invoke.side_effect = [summary_response, threat_response]

    with patch("agent_system.agents.llm", mock_llm), \
         patch("agent_system.agents.evaluate_stock_risk", return_value=(False, "SAFE")):

        updated_state = risk_management_node(state)

        # Assertions
        assert "risk_approved_stocks" in updated_state
        assert "RELIANCE.NS" in updated_state["risk_approved_stocks"]
        assert len(updated_state["risk_approved_stocks"]) == 1
        assert mock_llm.invoke.call_count == 2

def test_risk_management_node_rejects_low_margin_of_safety():
    """Test that stocks with margin_of_safety < 10.0% are rejected early."""
    state = {
        "macro_regime": "NEUTRAL",
        "macro_headlines": ["Market trades sideways."],
        "technical_results": {
            "WEAK_STOCK.NS": {
                "ticker": "WEAK_STOCK.NS",
                "margin_of_safety": 5.0,  # Fails < 10.0 threshold
            }
        },
        "stock_metadata": {},
        "messages": []
    }

    summary_response = MagicMock()
    summary_response.content = "Neutral market condition."
    mock_llm = MagicMock()
    mock_llm.invoke.return_value = summary_response

    with patch("agent_system.agents.llm", mock_llm):
        updated_state = risk_management_node(state)
        assert "WEAK_STOCK.NS" not in updated_state["risk_approved_stocks"]


def test_risk_management_node_vetoed_by_llm_threat():
    """Test that stocks flagged as THREATENED by the LLM are vetoed."""
    state = {
        "macro_regime": "NEUTRAL",
        "macro_headlines": ["Government announces strict price cap on telecom services."],
        "technical_results": {
            "TELECOM.NS": {
                "margin_of_safety": 20.0
            }
        },
        "stock_metadata": {
            "TELECOM.NS": {
                "sector": "Communication Services",
                "debt_to_equity": 50.0,
                "icr": 5.0,
                "beta": 1.0
            }
        },
        "messages": []
    }

    summary_response = MagicMock()
    summary_response.content = "Regulatory intervention threatens telecom earnings."

    threat_response = MagicMock()
    threat_response.content = '{"status": "THREATENED", "reason": "Immediate regulatory margin compression."}'

    mock_llm = MagicMock()
    mock_llm.invoke.side_effect = [summary_response, threat_response]

    with patch("agent_system.agents.llm", mock_llm), \
         patch("agent_system.agents.evaluate_stock_risk", return_value=(False, "SAFE")):

        updated_state = risk_management_node(state)
        assert "TELECOM.NS" not in updated_state["risk_approved_stocks"]

def test_technical_analyst_node():
    state = {
        "valuation_results": {
            "RELIANCE.NS": {"ticker": "RELIANCE.NS", "margin_of_safety": 15.0},
            "WEAK.NS": {"ticker": "WEAK.NS", "margin_of_safety": 20.0}
        },
        "messages": []
    }
    
    mock_tech_data = {
        "RELIANCE.NS": {"technical_passed": True, "reason": "Above 200 SMA"},
        "WEAK.NS": {"technical_passed": False, "reason": "Below 200 SMA"}
    }
    
    def mock_fetch(ticker):
        return mock_tech_data[ticker]
        
    with patch("agent_system.agents.fetch_technical_indicators", side_effect=mock_fetch):
        updated_state = technical_analyst_node(state)
        
        assert "RELIANCE.NS" in updated_state["technical_results"]
        assert "WEAK.NS" not in updated_state["technical_results"]