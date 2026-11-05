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
    capital_ratio: float
    credit_loss_ratio: float

# 2. Define State
class PortfolioState(TypedDict):
    nse_universe: List[str]
    screened_stocks: List[str]
    stock_metadata: dict[str, StockData] # Cached memory payload
    valuation_results: dict
    technical_results: dict
    global_macro_snapshot: dict
    macro_headlines: List[str]
    macro_regime: str
    risk_approved_stocks: List[str]
    selected_portfolio_stocks: List[str]
    db_path: str
    top_n: int
    hysteresis_buffer_pct: float
    max_per_sector: int
    messages: List[str]
