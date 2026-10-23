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

        market_price = fast.get("lastPrice") or info.get("currentPrice") or stock.history(period="1d")["Close"].iloc[-1] or 1000.0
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
                    "debt_to_equity": round(float(debt_to_equity), 2)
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
