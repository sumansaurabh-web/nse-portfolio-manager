import sqlite3
from unittest.mock import MagicMock, patch
from agent_system.persistence import save_run_to_sqlite
from agent_system.graph import database_persistence_node, email_notification_node

def test_sqlite_persistence_and_node(tmp_path):
    """Test saving portfolio runs, valuations, and logs to SQLite database."""
    d = tmp_path / "sub"
    d.mkdir()
    db_file = str(d / "test_portfolio.db")

    sample_state = {
        "risk_approved_stocks": ["TCS", "INFY"],
        "macro_threats_detected": ["Market is bullish."],
        "valuation_results": {
            "TCS": {"market_price": 2000.0, "intrinsic_value": 2500.0, "margin_of_safety": 25.0}
        },
        "messages": ["Test log message"]
    }

    # Save via persistence function
    save_run_to_sqlite(sample_state, db_path=db_file)

    # Verify records were inserted in SQLite
    conn = sqlite3.connect(db_file)
    cursor = conn.cursor()
    cursor.execute("SELECT approved_stocks FROM portfolio_runs")
    row = cursor.fetchone()
    assert row[0] == "TCS, INFY"
    
    cursor.execute("SELECT stock, margin_of_safety FROM stock_valuations")
    val_row = cursor.fetchone()
    assert val_row[0] == "TCS"
    assert val_row[1] == 25.0
    conn.close()

    # Test LangGraph node wrapper
    node_output = database_persistence_node(sample_state)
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
        