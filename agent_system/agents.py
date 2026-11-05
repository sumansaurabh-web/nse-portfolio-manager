import re
import json
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from langchain_core.messages import SystemMessage,HumanMessage
from agent_system.config import llm
from agent_system.state import PortfolioState
from agent_system.data_fetchers import (
    process_stock_fundamentals,
    fetch_macro_headlines,
    fetch_technical_indicators
    )
from agent_system.valuation import calculate_dcf_valuation
from agent_system.persistence import get_latest_portfolio_if_locked
from agent_system.selection import select_candidates_with_hysteresis_and_sector_cap
from agent_system.indicators import fetch_global_macro_indicators, fetch_macro_headlines

def screener_node(state: PortfolioState):
    """Multi-threaded quantitative stock screener processing all NSE 500 candidates."""
    raw_universe = state["nse_universe"]
    total_stocks = len(raw_universe)
    print(f"\n--- [1. Screener Agent] Multi-threaded screening of {total_stocks} NSE 500 stocks ---")
    
    passed_screening = []
    metadata_cache = {}
    
    # Run requests concurrently using 20 worker threads
    max_workers = 20
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        # Submit all stock tasks to thread pool
        future_to_ticker = {
            executor.submit(process_stock_fundamentals, ticker): ticker 
            for ticker in raw_universe
        }
        
        for future in as_completed(future_to_ticker):
            result = future.result()
            if result:
                ticker = result["ticker"]
                passed_screening.append(ticker)
                metadata_cache[ticker] = result["data"]

    # Fallback guard
    if not passed_screening:
        passed_screening = ["RELIANCE", "TCS", "INFY", "ITC", "LT"]

    print(f"\n   └─ Parallel Screener completed. Shortlisted {len(passed_screening)} stocks out of {total_stocks}.")
    return {
        "screened_stocks": passed_screening,
        "stock_metadata": metadata_cache,# Store in graph state
        "messages": state["messages"] + [f"Parallel Screener shortlisted {len(passed_screening)} stocks from NSE 500."]
    }

def valuation_node(state: PortfolioState):
    print("\n--- [2. Valuation Agent] Computing intrinsic valuation models ---")
    valuations = {}
    for stock in state["screened_stocks"]:
        meta = state["stock_metadata"].get(stock, {})
        market_price=meta.get("market_price")
        shares_outstanding=meta.get("shares_outstanding")
        net_income=meta.get("net_income")
        dcf_metrics = calculate_dcf_valuation(market_price, shares_outstanding, net_income)

        if dcf_metrics["status"] == "Success" and dcf_metrics["market_price"] > 0:
            print(f"   └─ 📊 {stock}: Price = ₹{dcf_metrics["market_price"]} | DCF Target = ₹{dcf_metrics["intrinsic_value"]} | Margin = {dcf_metrics["margin_of_safety"]}%")
            valuations[stock] = dcf_metrics
        else:
            print(f"   └─ ⚠️ {stock} — Skipping valuation ({dcf_metrics['status']})")

    return {
        "valuation_results": valuations,
        "messages": state["messages"] + ["Valuation models calculated using live market prices."]
    }

def macro_news_agent_node(state: PortfolioState):
    """Fetches live financial RSS feeds and uses Ollama to extract market sentiment."""
    print("\n--- [4. Macro News Agent] Scanning global & Indian financial RSS feeds ---")

    recent_headlines = fetch_macro_headlines()
            
    # Fallback simulation headlines if network is blocked
    if not recent_headlines:
        recent_headlines = [
            "RBI hints at stable interest rates in upcoming monetary policy",
            "FII inflows pick up pace across Indian equities",
            "Manufacturing sector sees robust Q3 growth momentum"
        ]

    print(f"   └─ Fetched {len(recent_headlines)} recent market headlines. Analyzing via Ollama...")
    
    headlines_text = "\n".join([f"- {h}" for h in recent_headlines])
    prompt = (
        f"You are an expert macroeconomic strategist analyzing current Indian market conditions:\n{headlines_text}\n\n"
        "Provide a concise 1-2 sentence macro summary highlighting key growth opportunities, sectoral tailwinds, or emerging risks. "
        "Do not just say 'None'—extract the prevailing market sentiment."
    )
    
    response = llm.invoke([HumanMessage(content=prompt)])
    analysis = response.content.strip()
    
    print(f"   └─ Macro Scan Result: {analysis}")
    
    return {
        "macro_threats_detected": [analysis],
        "messages": state["messages"] + [f"Macro News Agent summary: {analysis}"]
    }

def macro_news_agent_node(state: PortfolioState) -> dict:
    global_macro = fetch_global_macro_indicators()
    headlines = fetch_macro_headlines()
    
    prompt = f"""
    You are a senior macro-quantitative strategist for Indian Equities (NSE 500).
    Analyze the following multi-source market intelligence and output your regime assessment.

    CRITICAL REQUIREMENT:
    - Output your final verdict on the very first line as exactly one of: REGIME: BULLISH, REGIME: NEUTRAL, or REGIME: BEARISH.
    - Followed by your detailed analytical rationale.

    [QUANTITATIVE GLOBAL PROXIES]
    - Crude Oil (CL=F): {global_macro.get('crude_oil')}
    - US 10-Year Treasury Yield (^TNX): {global_macro.get('us_10y_yield')}
    - Dollar Index (DXY): {global_macro.get('dollar_index')}

    [QUALITATIVE MARKET HEADLINES]
    {headlines}
    """

    response = llm.invoke(prompt)
    content = response.content.strip() if hasattr(response, "content") else str(response)
    
    # Simple regex or string parsing to extract regime
    regime = "NEUTRAL"
    if "REGIME: BEARISH" in content.upper():
        regime = "BEARISH"
    elif "REGIME: BULLISH" in content.upper():
        regime = "BULLISH"
        
    return {
        "messages": [f"Macro Scan Result: {content}"],
        "global_macro_snapshot": global_macro,
        "macro_headlines": headlines,
        "macro_regime": regime  # Passed dynamically to downstream nodes
    }

def evaluate_stock_risk(macro_regime: str,sector: str, debt_to_equity: float, icr: float, beta: float, crar: float, net_npa:float) -> tuple[bool, str]:
    """Applies institutional standards for financials and dual D/E + ICR safety checks for non-financials."""
    sector_lower = sector.lower()
    
    # Dynamic Threshold Adjustment based on Macro Regime
    if macro_regime == "BEARISH":
        min_crar = 18.0                # Higher capital adequacy required for banks
        min_icr = 4.0                  # Higher interest coverage requirement
        print("⚠️ Bearish Macro Detected: Tightening risk and leverage thresholds.")
    elif macro_regime == "BULLISH":
        min_crar = 14.0
        min_icr = 2.5
        print("🚀 Bullish Macro Detected: Standard risk parameters applied.")
    else:
        min_crar = 16.0
        min_icr = 3.0

    # 1. Banks & Financial Services (Exempt from D/E and ICR; rely on beta and capital buffers)
    if any(k in sector_lower for k in ["financial", "bank", "nbfc", "insurance"]):
        if beta and beta > 1.8:
            return True, f"High market volatility beta for Financial stock ({round(beta, 2)} > 1.8)"
        elif crar < min_crar:
            return True, f"Capital adequacy required for banks when macro_regime is {macro_regime} then crar:{crar} >= min crar:{min_crar}"
        elif net_npa > 2.5:
            return True, f"Net NPA i.e. {net_npa} is above threshhold 2.5"
        return False, "SAFE (Financial Institutional Standards Applied)"
    
    # 2. Non-Financial Companies: Dual Solvency Check (D/E ceiling + Minimum ICR)
    
    # Set sector-specific maximum Debt-to-Equity ceilings (accommodating leases & capex)
    if any(k in sector_lower for k in ["industrial", "auto", "aviation", "consumer cyclical", "retail", "real estate", "utilities", "power"]):
        MAX_ALLOWED_DEBT_TO_EQUITY = 500.0  # 500% max for capital/lease-heavy sectors
    elif any(k in sector_lower for k in ["basic materials", "materials", "technology", "communication"]):
        MAX_ALLOWED_DEBT_TO_EQUITY = 300.0  # 300% max for hardware/materials
    else:
        MAX_ALLOWED_DEBT_TO_EQUITY = 180.0  # 180% strict max for asset-light software/FMCG

    # Rule A: Check if total debt load is dangerously high
    if debt_to_equity > MAX_ALLOWED_DEBT_TO_EQUITY:
        return True, f"Excessive Debt-to-Equity for {sector} ({round(debt_to_equity, 2)}% > {MAX_ALLOWED_DEBT_TO_EQUITY}% limit)"

    # Rule B: Check if operating earnings comfortably cover interest/lease expenses
    if icr < min_icr:
        return True, f"Insolvent Debt Servicing: Interest Coverage Ratio is too low ({icr}x < {min_icr}x required)"
        
    # Rule C: Volatility Check
    if beta and beta > 1.8:
        return True, f"High Volatility Beta ({round(beta, 2)} > 1.8)"
        
    return False, "SAFE"

def technical_analyst_node(state: PortfolioState):
    """Filters candidate stocks based on momentum, RSI, 200 SMA, and 50/200 SMA Golden alignment."""
    print("\n--- [3. Technical Analyst Agent] Verifying Trend & Golden Alignment ---")
    
    tech_passed_stocks = {}
    
    for ticker, data in state.get("valuation_results", {}).items():
        tech_metrics = fetch_technical_indicators(ticker)
        
        if tech_metrics["technical_passed"]:
            print(f"   └─ ✅ {ticker} PASSED Technical Check ({tech_metrics['reason']})")
            tech_passed_stocks[ticker] = {**data, "technical_data": tech_metrics}
        else:
            print(f"   └─ ❌ {ticker} REJECTED on Technical / Death Cross Breakdown ({tech_metrics['reason']})")
            
    return {
        "technical_results": tech_passed_stocks,
        "messages": state.get("messages", []) + [f"Technical Analyst (with Golden Cross check) passed {len(tech_passed_stocks)} candidates."]
    }

def risk_management_node(state: PortfolioState):
    """Enforces Margin of Safety, sector caps, and uses structured JSON reasoning for LLM risk checks."""
    print("\n--- [4. Risk Management Agent] Enforcing Margin of Safety, Macro AI & ICR Rules ---")
    
    macro_regime = state.get("macro_regime", "NEUTRAL")
    recent_headlines=state.get("macro_headlines")
    headlines_text = "\n".join([f"- {h}" for h in recent_headlines])
    prompt = (
        f"You are an expert macroeconomic strategist analyzing current Indian market conditions:\n{headlines_text}\n\n"
        "Provide a concise 1-2 sentence macro summary highlighting key growth opportunities, sectoral tailwinds, or emerging risks. "
        "Do not just say 'None'—extract the prevailing market sentiment."
    )
    
    response = llm.invoke([HumanMessage(content=prompt)])
    threats_text = response.content.strip()

    approved_stocks = []
    for stock, data in state["technical_results"].items():
        margin = data["margin_of_safety"]

        # Rule 1: Margin of Safety threshold
        if margin < 10.0:
            print(f"   └─ ❌ {stock} REJECTED (Margin of Safety {margin}% < 10%)")
            continue

        # Rule 2: Read cached metadata from state (Zero extra I/O)
        meta = state["stock_metadata"].get(stock, {})
        sector = meta.get("sector", "General")
        debt_to_equity = meta.get("debt_to_equity", 0.0)
        icr = meta.get("icr", 2.0)
        beta = meta.get("beta", 1.0)
        crar = meta.get("capital_ratio",0.0)
        net_npa=meta.get("credit_loss_ratio",0.99)

        # Rule 3: Advanced ICR & Financial Health Check
        is_unhealthy, health_reason = evaluate_stock_risk(macro_regime,sector, debt_to_equity, icr, beta, crar, net_npa)
        if is_unhealthy:
            print(f"   └─ ⚠️ VETOED (Balance Sheet): {stock} ({sector}) -> Reason: {health_reason}")
            continue

        # Rule 4: Structured System & User Prompts for qwen2.5:3b
        system_prompt = (
            "You are a disciplined quantitative risk analyst for an Indian Mutual Fund.\n"
            "Your job is to assess if macro market news contains a DIRECT, SEVERE threat (such as immediate government bans, major fraud, or extreme industry collapses) to a specific stock.\n"
            "DO NOT flag normal market consolidation, cooling volatility, routine Q2 earnings, or mild market corrections as threats.\n"
            "You MUST respond ONLY with a valid JSON object in this exact format:\n"
            '{"status": "SAFE", "reason": "brief reason"}\n'
            'or\n'
            '{"status": "THREATENED", "reason": "brief reason"}'
        )
        
        user_prompt = (
            f"Stock: {stock}\n"
            f"Sector: {sector}\n"
            f"Macro News Summary: {threats_text}\n\n"
            "Evaluate if this macro news represents an explicit, severe threat to this specific stock."
        )

        try:
            # Use SystemMessage + HumanMessage to guide qwen2.5:3b strictly
            response = llm.invoke([
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_prompt)
            ])
            
            # Clean response text to extract JSON
            clean_text = response.content.strip()
            if "```json" in clean_text:
                clean_text = clean_text.split("```json")[1].split("```")[0].strip()
            elif "```" in clean_text:
                clean_text = clean_text.split("```")[1].strip()

            parsed = json.loads(clean_text)
            status = parsed.get("status", "SAFE").upper()
            reason = parsed.get("reason", "")

        except Exception:
            # Fallback for small LLM parsing errors: default to SAFE if no explicit JSON error
            status = "SAFE"
            reason = "Default approval (No explicit severe JSON threat detected)."

        # Check verdict
        if status == "THREATENED":
            print(f"   └─ ⚠️ VETOED BY RISK AGENT: {stock} ({sector}) -> Reason: {reason}")
            continue

        approved_stocks.append(stock)
        # Append to qualified candidate pool if SAFE
        print(f"   └─ ✅ {stock} PASSED Risk Evaluation in '{sector}' (Margin: {margin}%)")

    print(f"   └- ✅ Risk-Approved Universe: {approved_stocks}")

    return {
        "risk_approved_stocks": approved_stocks,
        "messages": state["messages"] + [f"Risk management approved {len(approved_stocks)} candidates for selection."]
    }

def portfolio_selection_node(state: dict) -> dict:
    """
    Applies hysteresis buffer and relaxed sector cap on risk-approved stocks 
    to determine the final concentrated portfolio.
    """
    print("\n--- [5. Portfolio Selection Agent] Applying Hysteresis & Sector Cap ---")
    
    db_path = state.get("db_path", "portfolio_manager.db")
    latest_run = get_latest_portfolio_if_locked(db_path=db_path, holding_days=0)
    existing_tickers = latest_run.get("tickers", [])
    
    # Input candidates come from risk_management_node output
    risk_approved = state.get("risk_approved_stocks", [])
    valuation_results = state.get("valuation_results", {})
    
    # Build candidate list strictly from risk-approved stocks
    scored_candidates = []
    sector_mapping = {}
    for ticker in risk_approved:
        if ticker in valuation_results:
            metrics = valuation_results[ticker]
            scored_candidates.append({
                "ticker": ticker,
                "market_price": metrics.get("market_price", 0.0),
                "intrinsic_value": metrics.get("intrinsic_value", 0.0),
                "margin_of_safety": metrics.get("margin_of_safety", 0.0)
            })
            meta = state["stock_metadata"].get(ticker, {})
            sector_mapping[ticker]=meta.get("sector", "Unknown")
            
    if not scored_candidates:
        print("   ⚠️ No valid risk-approved candidates found for selection.")
        return {
            "selected_portfolio_stocks": existing_tickers, 
            "messages": state.get("messages", []) + ["Selection skipped: No risk-approved candidates."]
        }

    top_n = state.get("top_n", 20)
    buffer_pct = state.get("hysteresis_buffer_pct", 0.10)
    max_per_sector = state.get("max_per_sector", 3)
    
    # Apply selection logic
    final_selection = select_candidates_with_hysteresis_and_sector_cap(
        existing_tickers=existing_tickers,
        scored_candidates=scored_candidates,
        sector_mapping=sector_mapping,
        top_n=top_n,
        buffer_pct=buffer_pct,
        max_per_sector=max_per_sector
    )
    
    print(f"   └- 🎯 Final Selected Portfolio: {final_selection}")
    
    return {
        "selected_portfolio_stocks": final_selection,
        "messages": state.get("messages", []) + [f"Selected top {top_n} concentrated stocks."]
    }
