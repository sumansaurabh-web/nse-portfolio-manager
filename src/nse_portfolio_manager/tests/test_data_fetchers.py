import pytest
import pandas as pd
from unittest.mock import MagicMock, patch
from agent_system.data_fetchers import process_stock_fundamentals, get_nse500_universe

@patch("agent_system.data_fetchers.requests.get")
def test_get_nse500_universe_success(mock_get):
    """Test successful fetching of the Nifty 500 CSV from NSE archives."""
    mock_response = MagicMock()
    mock_response.text = "Symbol,Company Name\nTCS,Tata Consultancy Services\nINFY,Infosys Ltd"
    mock_response.raise_for_status.return_value = None
    mock_get.return_value = mock_response

    symbols = get_nse500_universe(limit=2)
    assert symbols == ["TCS", "INFY"]

@patch("agent_system.data_fetchers.requests.get")
def test_get_nse500_universe_fallback(mock_get):
    """Test fallback mechanism when NSE archives fail to download."""
    mock_get.side_effect = Exception("Network Timeout")
    symbols = get_nse500_universe()
    assert "RELIANCE" in symbols
    assert "TCS" in symbols

@patch("agent_system.data_fetchers.yf.Ticker")
def test_process_stock_fundamentals_valid(mock_ticker_class):
    """Test successful extraction and filtering of fundamental data."""
    mock_instance = MagicMock()
    
    # 1. Mock info dictionary
    mock_info = {
        "currentPrice": 2500.0,
        "trailingPE": 20.0,
        "marketCap": 15_000_000_000,
        "sector": "Energy",
        "beta": 1.1,
        "ebitda": 5000.0,
        "totalDebt": 10000.0,
        "debtToEquity": 80.0,
        "interestExpense": 1000.0,
        "sharesOutstanding": 1_000_000_000
    }
    mock_instance.info = mock_info
    mock_instance.fast_info = {
        "lastPrice": 2500.0,
        "trailingPE": 20.0,
        "marketCap": 15_000_000_000
    }

    # 2. Mock financial statements (Income Statement)
    mock_financials = pd.DataFrame(
        {
            "2026-03-31": [100.0, 1000.0, 500.0]
        },
        index=["Provision For Credit Losses", "Net Interest Income", "Net Income"]
    )
    mock_instance.financials = mock_financials

    # 3. Mock balance sheet statement
    mock_balance_sheet = pd.DataFrame(
        {
            "2026-03-31": [2000.0, 10000.0]
        },
        index=["Stockholders Equity", "Total Assets"]
    )
    mock_instance.balance_sheet = mock_balance_sheet

    mock_ticker_class.return_value = mock_instance

    # Execute helper
    result = process_stock_fundamentals("RELIANCE")

    # Assertions
    assert result is not None
    assert result["ticker"] == "RELIANCE"
    assert result["data"]["market_price"] == 2500.0
    assert result["data"]["pe_ratio"] == 20.0
    assert result["data"]["icr"] == 5.0  # ebitda (5000) / interest_expense (1000)
    assert result["data"]["debt_to_equity"] == 80.0
    assert result["data"]["capital_ratio"] == 0.2  # 2000 / 10000
    assert result["data"]["credit_loss_ratio"] == 0.1  # 100 / 1000

@patch("agent_system.data_fetchers.yf.Ticker")
def test_process_stock_fundamentals_filtered_out(mock_ticker_class):
    """Test that stocks failing PE or Market Cap limits are filtered out."""
    mock_instance = MagicMock()
    mock_instance.info = {"trailingPE": 45.0, "marketCap": 15_000_000_000}
    mock_instance.fast_info = {"lastPrice": 100.0, "trailingPE": 45.0, "marketCap": 15_000_000_000}
    mock_instance.financials = pd.DataFrame()
    mock_instance.balance_sheet = pd.DataFrame()
    
    mock_ticker_class.return_value = mock_instance

    result = process_stock_fundamentals("OVERVALUED_STOCK")
    assert result is None
    