import sqlite3
import pandas as pd

def display_portfolio_database(db_path: str = "portfolio_manager.db"):
    """Connects to SQLite and displays historical runs and stock valuations."""
    try:
        conn = sqlite3.connect(db_path)
        print(f"=== Connected to SQLite Database: {db_path} ===\n")
        
        # 1. Query Portfolio Runs History
        print("--- 1. Historical Portfolio Runs ---")
        runs_df = pd.read_sql_query("SELECT * FROM portfolio_runs", conn)
        if runs_df.empty:
            print("No portfolio runs found in the database yet. Run main.py first!")
        else:
            print(runs_df.to_string(index=False))
            
        print("\n" + "="*50 + "\n")
        
        # 2. Query Stock Valuations for All Runs
        print("--- 2. Stock Valuations & Margins of Safety ---")
        valuations_query = """
            R.timestamp, V.stock, V.market_price, V.intrinsic_value, V.margin_of_safety 
            FROM stock_valuations V
            JOIN portfolio_runs R ON V.run_id = R.id
        """
        val_df = pd.read_sql_query(f"SELECT {valuations_query}", conn)
        if val_df.empty:
            print("No stock valuations found.")
        else:
            print(val_df.to_string(index=False))
            
        conn.close()
    except Exception as e:
        print(f"Error reading database: {e}")

if __name__ == "__main__":
    display_portfolio_database()