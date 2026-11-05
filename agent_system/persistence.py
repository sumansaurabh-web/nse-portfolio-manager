import os
import sqlite3
import json
import smtplib
from datetime import datetime, timedelta
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

def save_run_to_sqlite(final_state: dict):
    """Creates SQLite tables and persists daily portfolio runs and agent logs."""
    db_path=final_state.get("db_path")
    print(f"\n--- [Persistence Agent] Saving portfolio run to SQLite database ({db_path}) ---")

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # 1. Create Runs Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS portfolio_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT,
            approved_stocks TEXT,
            macro_summary TEXT
        )
    """)
    
    # 2. Create Valuation Details Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS stock_valuations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id INTEGER,
            stock TEXT,
            market_price REAL,
            intrinsic_value REAL,
            margin_of_safety REAL,
            FOREIGN KEY(run_id) REFERENCES portfolio_runs(id)
        )
    """)
    
    # 3. Create Execution Logs Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS execution_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id INTEGER,
            log_message TEXT,
            FOREIGN KEY(run_id) REFERENCES portfolio_runs(id)
        )
    """)
    
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    approved_str = ", ".join(final_state.get("selected_portfolio_stocks", []))
    macro_summary_payload = {
        "regime": final_state.get("macro_regime", "NEUTRAL"),
        "global_indicators": final_state.get("global_macro_snapshot"),
        "headlines": final_state.get("macro_headlines")[:5]  # Store top 5 relevant headlines
    }
    macro_summary = json.dumps(macro_summary_payload)
    
    # Insert main run summary
    cursor.execute(
        "INSERT INTO portfolio_runs (timestamp, approved_stocks, macro_summary) VALUES (?, ?, ?)",
        (timestamp, approved_str, macro_summary)
    )
    run_id = cursor.lastrowid
    
    # Insert stock valuations for this run
    for stock, val_data in final_state.get("valuation_results", {}).items():
        cursor.execute(
            "INSERT INTO stock_valuations (run_id, stock, market_price, intrinsic_value, margin_of_safety) VALUES (?, ?, ?, ?, ?)",
            (run_id, stock, val_data["market_price"], val_data["intrinsic_value"], val_data["margin_of_safety"])
        )
        
    # Insert execution logs
    for log in final_state.get("messages", []):
        cursor.execute(
            "INSERT INTO execution_logs (run_id, log_message) VALUES (?, ?)",
            (run_id, log)
        )
        
    conn.commit()
    conn.close()
    print(f"   └─ ✅ Successfully saved run ID {run_id} to database.")

def send_email_notification(final_state: dict):
    """Sends the final approved portfolio picks and macro summary via email."""
    print("\n--- [Notification Agent] Preparing email dispatch... ---")

    sender_email = os.getenv("SENDER_EMAIL")
    sender_password = os.getenv("EMAIL_APP_PASSWORD")
    receiver_email = os.getenv("RECEIVER_EMAIL")

    if not sender_email or not sender_password or not receiver_email:
        print("   └─ ⚠️ Warning: Email credentials missing in .env. Skipping email dispatch.")
        return 

    approved_stocks = final_state.get("selected_portfolio_stocks", [])
    macro_summary = " ".join(final_state.get("macro_threats_detected", ["No macro threats reported."]))
    valuations = final_state.get("valuation_results", {})

    # Construct Email HTML Body
    html_content = f"""
    <html>
      <body style="font-family: Arial, sans-serif; color: #333;">
        <h2 style="color: #1f4e78;">📈 NSE 500 Autonomous Portfolio Update</h2>
        <p>Your multi-agent portfolio manager has successfully completed its daily run.</p>
        
        <h3 style="color: #2e75b6;">🏆 Approved Portfolio Candidates</h3>
        <ul>
    """

    for stock in approved_stocks:
        val = valuations.get(stock, {})
        price = val.get("market_price", "N/A")
        target = val.get("intrinsic_value", "N/A")
        margin = val.get("margin_of_safety", "N/A")
        html_content += f"<li><b>{stock}</b> — Market: ₹{price} | DCF Target: ₹{target} | Margin of Safety: <b>{margin}%</b></li>"
        
    html_content += f"""
        </ul>
        
        <h3 style="color: #2e75b6;">🌍 Macroeconomic Intelligence</h3>
        <p style="background-color: #f2f2f2; padding: 10px; border-radius: 5px;">{macro_summary}</p>
        
        <p style="font-size: 12px; color: #777; margin-top: 20px;">Generated autonomously by your LangGraph AI Portfolio Manager.</p>
      </body>
    </html>
    """

    try:
        # Set up MIME
        message = MIMEMultipart("alternative")
        message["Subject"] = f"📈 Portfolio Update: {len(approved_stocks)} Stocks Approved"
        message["From"] = sender_email
        message["To"] = receiver_email
        
        message.attach(MIMEText(html_content, "html"))
        
        # Connect to Gmail SMTP Server (Port 587 for TLS)
        with smtplib.SMTP("smtp.gmail.com", 587) as server:
            server.starttls()
            server.login(sender_email, sender_password)
            server.sendmail(sender_email, receiver_email, message.as_string())
            
        print(f"   └─ ✅ Successfully sent email notification to {receiver_email}")

    except Exception as e:
        print(f"   └─ ❌ Failed to send email: {e}")

def get_latest_portfolio_if_locked(db_path: str = "portfolio_manager.db", holding_days: int = 7) -> dict:
    """
    Checks if a portfolio was saved within the last `holding_days`.
    Returns the locked portfolio if within the window, otherwise indicates a refresh is needed.
    """
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    cursor.execute("""
            CREATE TABLE IF NOT EXISTS portfolio_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT,
                approved_stocks TEXT,
                macro_summary TEXT
            )
        """)
    
    cursor.execute('SELECT timestamp, approved_stocks FROM portfolio_runs ORDER BY id DESC LIMIT 1')
    row = cursor.fetchone()
    conn.close()
    
    if row:
        last_timestamp = datetime.fromisoformat(row[0])
        if datetime.now() - last_timestamp < timedelta(days=holding_days):
            print(f"\n--- [Holding Period Lock] Active portfolio from {row[0]} is locked for {holding_days} days. ---")
            return {
                "locked": True,
                "tickers": [item.strip() for item in row[1].split(",")] if row[1] else []
            }
            
    return {"locked": False, "tickers": []}