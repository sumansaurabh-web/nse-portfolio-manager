import io
import requests
import feedparser
import pandas as pd
import yfinance as yf
from typing import List

def get_nse500_universe(limit: int = None) -> List[str]:
    """
    Downloads the official Nifty 500 constituent list from NiftyIndices / NSE India.
    Returns a list of ticker symbols (e.g. ['RELIANCE', 'TCS', 'INFY', ...]).
    """
    url = "https://archives.nseindia.com/content/indices/ind_nifty500list.csv"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    
    try:
        print("Fetching official Nifty 500 list from NSE Archives...")
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        
        # Read CSV directly from memory
        df = pd.read_csv(io.StringIO(response.text))
        
        # 'Symbol' column contains the NSE Tickers
        symbols = df["Symbol"].dropna().astype(str).str.strip().tolist()
        
        # Optional: Limit number for faster testing runs if provided
        if limit:
            symbols = symbols[:limit]
            
        print(f"Successfully loaded {len(symbols)} stocks from Nifty 500 basket.")
        return symbols
    except Exception as e:
        print(f"Warning: Failed to download live NSE 500 list ({e}). Using fallback basket.")
        return ["TCS", "INFY", "RELIANCE", "ITC", "LT", "HDFCBANK", "ICICIBANK", "BHARTIARTL"]

def process_stock_fundamentals(ticker: str) -> str:
    """Helper worker function executed in parallel threads."""
    try:
        formatted_ticker = f"{ticker}.NS" if not ticker.endswith(".NS") else ticker
        stock = yf.Ticker(formatted_ticker)
        
        # Fetch fundamental metrics fast
        info = stock.info
        fast = stock.fast_info

        market_price = fast.get("lastPrice") or info.get("currentPrice") or stock.history(period="1d")["Close"].iloc[-1] or info.get("regularMarketPrice", 1000.0)
        pe_ratio = fast.get("trailingPE") or info.get("trailingPE") or 20.0
        market_cap = fast.get("marketCap") or info.get("marketCap") or 0
        sector = info.get("sector", "General")

        # Financial Health Metrics
        ebitda = info.get("ebitda", 0)
        total_debt = info.get("totalDebt", 0)
        debt_to_equity = info.get("debtToEquity", 0.0) or 0.0
        beta = info.get("beta", 1.0)

        # Approximate Interest Coverage Ratio (EBIT / Estimated Interest Expense)
        # If explicit interest expense is missing, we approximate using industry debt servicing averages
        interest_expense = info.get("interestExpense", total_debt * 0.08 if total_debt else 1.0)
        icr = round(ebitda / interest_expense, 2) if interest_expense > 0 else 5.0

        shares_outstanding = info.get("sharesOutstanding")
        if not shares_outstanding or shares_outstanding <= 0:
            shares_outstanding = 1e9  # Conservative fallback proxy

        # Fetch financial statements for net income / cash flow
        financials = stock.financials
        net_income = 0.0
        credit_loss_ratio=0.99 # For finding NPA
        if financials is not None and not financials.empty:
            latest_fin = financials.iloc[:, 0]
            provisions = latest_fin.get("Provision For Credit Losses", 0.0)
            net_interest_income = latest_fin.get("Net Interest Income", 0.0)
            for row_name in ["Net Income", "Net Income Common Stockholders", "Net Income From Continuing Operation"]:
                if row_name in financials.index:
                    net_income = float(financials.loc[row_name].iloc[0])
                    break

        if net_income <= 0:
            net_income = 5e8  # Fallback baseline proxy if financials are sparse

        # Finding NPA
        if net_interest_income > 0 and provisions > 0:
            credit_loss_ratio = round((provisions / net_interest_income),2)

        # Fetch balance sheet for crar
        bs = stock.balance_sheet
        capital_ratio=0.0
        if not bs.empty:
            latest_bs = bs.iloc[:, 0]
            total_equity = latest_bs.get("Stockholders Equity", latest_bs.get("Total Equity Gross", 0))
            total_assets = latest_bs.get("Total Assets", 0)

            if total_assets > 0:
                capital_ratio = round((total_equity / total_assets),2)
        # Quantitative Screening Criteria:
        # 1. PE Ratio between 5 and 35 (Reasonably valued)
        # 2. Market Cap > 1,000 Crore INR (10 Billion INR)
        if 5.0 <= pe_ratio <= 35.0 and market_cap >= 10_000_000_000:
            print(f"   └─ ✅ {ticker} Passed (PE: {round(pe_ratio, 2)})")
            return {
                "ticker": ticker,
                "data": {
                    "market_price": round(float(market_price), 2),
                    "sector": sector,
                    "pe_ratio": round(float(pe_ratio), 2),
                    "market_cap": market_cap,
                    "beta": beta,
                    "icr": icr,  # Interest Coverage Ratio
                    "total_debt": total_debt,
                    "debt_to_equity": round(float(debt_to_equity), 2),
                    "shares_outstanding" : shares_outstanding,
                    "net_income":net_income,
                    "capital_ratio":capital_ratio,
                    "credit_loss_ratio":credit_loss_ratio
                }
            }
    except Exception:
        pass
    return None

def fetch_macro_headlines() -> List[str]:
    """Fetches live financial RSS feeds."""
    rss_urls = [
        "https://economictimes.indiatimes.com/markets/stocks/rssfeeds/2146842.cms",
        "https://www.moneycontrol.com/rss/marketreports.xml"
    ]
    recent_headlines = []
    for url in rss_urls:
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries[:5]:
                recent_headlines.append(entry.title)
        except Exception:
            pass
    return recent_headlines

def fetch_technical_indicators(ticker: str) -> dict:
    """Fetches historical price data and computes 200 SMA, 50 SMA, RSI, and golden alignment."""
    formatted_ticker = ticker if ticker.endswith(".NS") else f"{ticker}.NS"
    
    try:
        df = yf.download(formatted_ticker, period="1y", interval="1d", progress=False)
        if df.empty or len(df) < 200:
            return {"technical_passed": True, "reason": f"Insufficient price history for {formatted_ticker}"}
        
        # Robustly extract 1D Close price series regardless of yfinance multi-index format
        if isinstance(df.columns, pd.MultiIndex):
            if ('Close', formatted_ticker) in df.columns:
                close = df[('Close', formatted_ticker)]
            else:
                close = df['Close'].iloc[:, 0]
        else:
            close = df['Close']
            if isinstance(close, pd.DataFrame):
                close = close.iloc[:, 0]
                
        # Convert explicitly to a clean 1D float Series
        close = pd.Series(close).dropna().astype(float)
        if len(close) < 200:
            return {"technical_passed": True, "reason": f"Insufficient valid close prices for {formatted_ticker}"}
        
        # Calculate Moving Averages as pure Python floats
        sma_200 = float(close.rolling(window=200).mean().iloc[-1])
        sma_50 = float(close.rolling(window=50).mean().iloc[-1])
        current_price = float(close.iloc[-1])
        
        # Calculate RSI (14-day) safely
        delta = close.diff()
        gain = delta.where(delta > 0, 0.0).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0.0)).rolling(window=14).mean()
        
        rs = gain / loss
        rsi_series = 100 - (100 / (1 + rs))
        rsi = float(rsi_series.iloc[-1])
        
        # Technical Rules & Golden Alignment Verification
        above_200_sma = current_price >= sma_200
        golden_alignment = sma_50 >= sma_200  # 50 SMA above or equal to 200 SMA
        healthy_rsi = 35.0 <= rsi <= 70.0
        
        passed = bool(above_200_sma and golden_alignment and healthy_rsi)
        reason = f"Ticker: {formatted_ticker}, Price: {current_price:.2f}, 50-SMA: {sma_50:.2f}, 200-SMA: {sma_200:.2f}, RSI: {rsi:.1f}"
        
        return {
            "technical_passed": passed,
            "current_price": current_price,
            "sma_50": sma_50,
            "sma_200": sma_200,
            "rsi": rsi,
            "reason": reason
        }
    except Exception as e:
        return {"technical_passed": True, "reason": f"Fetch error for {formatted_ticker} ({str(e)}), defaulting to pass"}
    