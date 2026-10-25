from typing import TypedDict, List

# 1. Define Stock Data Container
class StockData(TypedDict):
    market_price: float
    sector: str
    pe_ratio: float
    market_cap: float
    beta: float
    icr: float
    total_debt: float
    debt_to_equity: float
    shares_outstanding:float
    net_income: float

# 2. Define State
class PortfolioState(TypedDict):
    nse_universe: List[str]
    screened_stocks: List[str]
    stock_metadata: dict[str, StockData] # Cached memory payload
    valuation_results: dict
    macro_threats_detected: List[str]
    risk_approved_stocks: List[str]
    messages: List[str]
