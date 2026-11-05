import sqlite3
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch
from agent_system.persistence import save_run_to_sqlite, get_latest_portfolio_if_locked
from agent_system.graph import database_persistence_node, email_notification_node

def test_sqlite_persistence_and_node(tmp_path):
    """Test saving portfolio runs, valuations, and logs to SQLite database."""

    sample_state = {
        "selected_portfolio_stocks": ["TCS", "INFY"],
        "macro_threats_detected": ["Market is bullish."],
        "valuation_results": {
            "TCS": {"market_price": 2000.0, "intrinsic_value": 2500.0, "margin_of_safety": 25.0}
        },
        "db_path":"test_portfolio.db",
        "messages": ["Test log message"],
        "macro_regime":"NEUTRAL",
        "global_macro_snapshot":"the news",
        "macro_headlines":["A","B","C","D","E","F"]
    }

    # Test LangGraph node wrapper
    node_output = database_persistence_node(sample_state)

    # Verify records were inserted in SQLite
    conn = sqlite3.connect("test_portfolio.db")
    cursor = conn.cursor()
    cursor.execute("SELECT approved_stocks FROM portfolio_runs")
    row = cursor.fetchone()
    assert row[0] == "TCS, INFY"
    
    cursor.execute("SELECT stock, margin_of_safety FROM stock_valuations")
    val_row = cursor.fetchone()
    assert val_row[0] == "TCS"
    assert val_row[1] == 25.0
    conn.close()

    assert "SQLite" in node_output["messages"][-1]

@patch("agent_system.persistence.smtplib.SMTP")
def test_email_notification_node(mock_smtp_class):
    """Test email notification dispatch using mocked SMTP server."""
    with patch.dict("os.environ", {"SENDER_EMAIL": "test@gmail.com", "EMAIL_APP_PASSWORD": "xyz", "RECEIVER_EMAIL": "rec@gmail.com"}):
        sample_state = {
            "risk_approved_stocks": ["TCS"],
            "macro_threats_detected": ["Stable"],
            "valuation_results": {"TCS": {"market_price": 2000.0, "intrinsic_value": 2500.0, "margin_of_safety": 25.0}},
            "messages": []
        }

        email_notification_node(sample_state)
        mock_smtp_class.assert_called_once()

def test_holding_lock_when_no_previous_run(tmp_path):
    """Test that when no runs exist, the lock is inactive (locked = False)."""
    db_file = tmp_path / "test_portfolio.db"
    
    result = get_latest_portfolio_if_locked(db_path=str(db_file))
    
    assert result["locked"] is False
    assert result["tickers"] == []

def test_holding_lock_active_within_7_days(tmp_path):
    """Test that an active portfolio saved recently is correctly recognized as locked."""
    
    # Save a portfolio run with the current timestamp
    sample_state = {
        "selected_portfolio_stocks": ["RELIANCE", "TCS"],
        "macro_threats_detected": ["Market is bullish."],
        "valuation_results": {
            "TCS": {"market_price": 2000.0, "intrinsic_value": 2500.0, "margin_of_safety": 25.0}
        },
        "db_path":str(tmp_path/"test_portfolio.db"),
        "messages": ["Test log message"],
        "macro_headlines":["A","B","C","D","E","F"]
    }

    save_run_to_sqlite(sample_state)
    
    # Check lock status immediately
    result = get_latest_portfolio_if_locked(db_path=str(tmp_path/"test_portfolio.db"), holding_days=7)
    
    assert result["locked"] is True
    assert result["tickers"] == ["RELIANCE", "TCS"]

def test_holding_lock_expired_after_7_days(tmp_path):
    """Test that a portfolio saved more than 7 days ago bypasses the lock."""
    db_file = tmp_path / "test_portfolio.db"
    
    # Manually insert an old portfolio run (8 days ago)
    conn = sqlite3.connect(db_file)
    cursor = conn.cursor()
    cursor.execute("""
            CREATE TABLE IF NOT EXISTS portfolio_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT,
                approved_stocks TEXT,
                macro_summary TEXT
            )
        """)
    old_timestamp = (datetime.now() - timedelta(days=8)).isoformat()
    cursor.execute('INSERT INTO portfolio_runs (timestamp, approved_stocks) VALUES (?, ?)', (old_timestamp, "INFY.NS,WIPRO.NS"))
    conn.commit()
    conn.close()
    
    # Check lock status (should be expired)
    result = get_latest_portfolio_if_locked(db_path=str(db_file), holding_days=7)
    
    assert result["locked"] is False
    assert result["tickers"] == []        