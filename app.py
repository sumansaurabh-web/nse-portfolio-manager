import sqlite3
import pandas as pd
import streamlit as st

# Page Configuration
st.set_page_config(
    page_title="NSE 500 Autonomous Portfolio Manager",
    page_icon="📈",
    layout="wide"
)

# Database Connection Helper
def get_db_connection(db_path: str = "portfolio_manager.db"):
    try:
        conn = sqlite3.connect(db_path)
        return conn
    except Exception as e:
        st.error(f"Failed to connect to database: {e}")
        return None

def load_data():
    conn = get_db_connection()
    if not conn:
        return pd.DataFrame(), pd.DataFrame(), pd.DataFrame()
    
    runs_df = pd.read_sql_query("SELECT * FROM portfolio_runs ORDER BY id DESC", conn)
    valuations_df = pd.read_sql_query("SELECT * FROM stock_valuations", conn)
    logs_df = pd.read_sql_query("SELECT * FROM execution_logs", conn)
    conn.close()
    
    return runs_df, valuations_df, logs_df

# Main App Layout
st.title("📈 Autonomous NSE 500 Portfolio Manager Dashboard")
st.markdown("Monitor multi-agent execution runs, DCF stock valuations, macroeconomic intelligence, and risk-vetted portfolio allocations.")

runs_df, valuations_df, logs_df = load_data()

if runs_df.empty:
    st.warning("⚠️ No portfolio runs found in `portfolio_manager.db`. Run your `main.py` script first to generate data!")
else:
    # Top-Level Metrics
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Total Execution Runs", len(runs_df))
    with col2:
        latest_run = runs_df.iloc[0]
        st.metric("Latest Run Timestamp", latest_run["timestamp"])
    with col3:
        latest_approved = latest_run["approved_stocks"]
        st.metric("Latest Approved Picks Count", len(latest_approved.split(",")) if latest_approved else 0)

    st.markdown("---")

    # Historical Runs Overview Section
    st.subheader("🕒 Historical Portfolio Execution Runs")
    st.dataframe(runs_df, use_container_width=True)

    st.markdown("---")

    # Detailed Run Inspection Section
    st.subheader("🔍 Deep-Dive Run Inspector")
    
    # Dropdown to select a specific run ID
    run_options = runs_df["id"].tolist()
    selected_run_id = st.selectbox("Select Run ID to Inspect Details:", run_options)
    
    if selected_run_id:
        selected_run = runs_df[runs_df["id"] == selected_run_id].iloc[0]
        
        col_a, col_b = st.columns(2)
        with col_a:
            st.markdown(f"**Execution Timestamp:** {selected_run['timestamp']}")
            st.markdown(f"**Approved Stocks:** `{selected_run['approved_stocks']}`")
        with col_b:
            st.markdown(f"**Macroeconomic Intelligence Summary:**")
            st.info(selected_run["macro_summary"])
            
        # Tabs for Valuations and Logs
        tab1, tab2 = st.tabs(["📊 Stock Valuations & Margins of Safety", "📜 Agent Execution Logs"])
        
        with tab1:
            run_vals = valuations_df[valuations_df["run_id"] == selected_run_id]
            if run_vals.empty:
                st.info("No valuation records found for this run.")
            else:
                # Format table for clean viewing
                display_vals = run_vals[["stock", "market_price", "intrinsic_value", "margin_of_safety"]].copy()
                display_vals.columns = ["Stock Ticker", "Market Price (₹)", "DCF Intrinsic Value (₹)", "Margin of Safety (%)"]
                st.dataframe(display_vals, use_container_width=True)
                
                # Simple bar chart of margins of safety
                st.bar_chart(display_vals.set_index("Stock Ticker")["Margin of Safety (%)"])

        with tab2:
            run_logs = logs_df[logs_df["run_id"] == selected_run_id]
            if run_logs.empty:
                st.info("No execution logs found for this run.")
            else:
                for idx, row in run_logs.iterrows():
                    st.text(row["log_message"])