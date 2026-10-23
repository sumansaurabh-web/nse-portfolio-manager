import pytest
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
    mock_info = MagicMock()
    mock_info.get.side_effect = lambda key, default=None: {
        "currentPrice": 2500.0,
        "trailingPE": 20.0,
        "marketCap": 15_000_000_000,
        "sector": "Energy",
        "beta": 1.1,
        "ebitda": 5000,
        "totalDebt": 10000,
        "debtToEquity": 80.0,
        "interestExpense": 1000
    }.get(key, default)
    
    mock_instance.info = mock_info
    mock_instance.fast_info = {
        "lastPrice": 2500.0,
        "trailingPE": 20.0,
        "marketCap": 15_000_000_000
    }
    mock_ticker_class.return_value = mock_instance

    result = process_stock_fundamentals("RELIANCE")
    assert result is not None
    assert result["ticker"] == "RELIANCE"
    assert result["data"]["icr"] == 5.0
    assert result["data"]["debt_to_equity"] == 80.0

@patch("agent_system.data_fetchers.yf.Ticker")
def test_process_stock_fundamentals_filtered_out(mock_ticker_class):
    """Test that stocks failing fundamental filters (e.g., P/E 50) return None."""
    mock_instance = MagicMock()
    mock_info = MagicMock()
    mock_info.get.side_effect = lambda key, default=None: {
        "currentPrice": 1000.0,
        "trailingPE": 50.0,  # Fails filter
        "marketCap": 50_000_000_000,
        "sector": "Technology",
    }.get(key, default)
    
    mock_instance.info = mock_info
    mock_instance.fast_info = {"lastPrice": 1000.0, "trailingPE": 50.0, "marketCap": 50_000_000_000}
    mock_ticker_class.return_value = mock_instance

    result = process_stock_fundamentals("BADSTOCK")
    assert result is None
    