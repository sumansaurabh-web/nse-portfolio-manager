import yfinance as yf

def fetch_global_macro_indicators() -> dict:
    """
    Fetches key global macro indicators impacting Indian markets using yfinance:
    - Crude Oil (CL=F): Impacts India's import bill, inflation, and fiscal deficit.
    - US 10Y Treasury Yield (^TNX): Drives FII capital flight from emerging markets.
    - Dollar Index (DX-Y.NYB): Measures USD strength vs INR pressure.
    """
    tickers = {
        "crude_oil": "CL=F",
        "us_10y_yield": "^TNX",
        "dollar_index": "DX-Y.NYB"
    }
    
    macro_data = {}
    for key, symbol in tickers.items():
        try:
            t = yf.Ticker(symbol)
            hist = t.history(period="5d")
            if not hist.empty:
                current_price = float(hist["Close"].iloc[-1])
                prev_price = float(hist["Close"].iloc[-2]) if len(hist) > 1 else current_price
                pct_change = ((current_price - prev_price) / prev_price) * 100
                macro_data[key] = {
                    "price": round(current_price, 2),
                    "change_pct": round(pct_change, 2)
                }
            else:
                macro_data[key] = {"price": 0.0, "change_pct": 0.0}
        except Exception as e:
            macro_data[key] = {"error": str(e)}
            
    return macro_data

def fetch_macro_headlines() -> list[str]:
    """
    Fetches recent news headlines related to Indian markets using yfinance (^NSEI).
    Captures qualitative sentiment, RBI policy hints, and FII/DII flow news.
    """
    try:
        nifty = yf.Ticker("^NSEI")
        news_items = nifty.news
        headlines = []
        
        for item in news_items:
            # Handle different yfinance response structures safely
            title = item.get("title") or item.get("content", {}).get("title")
            if title:
                headlines.append(title)
                
        return headlines[:8]  # Return top 8 most recent headlines
    except Exception as e:
        return [f"Unable to fetch macro headlines: {str(e)}"]