import yfinance as yf
import pandas as pd

def calculate_dcf_valuation(market_price: float, shares_outstanding: float, net_income: float) -> dict:
    """Calculates fundamental DCF intrinsic value using yfinance financial statements."""
    
    try:
        # DCF 5-Year Projection Parameters
        growth_rate = 0.08      # 8% conservative annual growth
        discount_rate = 0.11    # 11% WACC / discount rate
        terminal_growth = 0.04  # 4% perpetual terminal growth rate
        
        projected_fcf_sum = 0.0
        fcf = net_income
        for year in range(1, 6):
            fcf *= (1 + growth_rate)
            projected_fcf_sum += fcf / ((1 + discount_rate) ** year)
            
        terminal_value = (fcf * (1 + terminal_growth)) / (discount_rate - terminal_growth)
        discounted_terminal = terminal_value / ((1 + discount_rate) ** 5)
        
        intrinsic_value = max(0.0, (projected_fcf_sum + discounted_terminal) / shares_outstanding)
        margin_of_safety = ((intrinsic_value - market_price) / market_price) * 100 if market_price > 0 else 0.0

        return {
            "market_price": float(market_price),
            "intrinsic_value": float(intrinsic_value),
            "margin_of_safety": float(margin_of_safety),
            "status": "Success"
        }
    except Exception as e:
        return {"market_price": 0.0, "intrinsic_value": 0.0, "margin_of_safety": 0.0, "status": f"Error: {str(e)}"}
    