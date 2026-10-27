import pytest
from agent_system.selection import select_candidates_with_hysteresis_and_sector_cap

def test_hysteresis_buffer_prevents_minor_turnover():
    """
    Verifies that a new challenger scoring higher than an existing holding 
    fails to replace it unless it exceeds the 10% hysteresis buffer hurdle.
    """
    # 1. Existing portfolio holdings
    existing_tickers = ["STOCK_A", "STOCK_B", "STOCK_C", "STOCK_D"]
    
    # 2. Scored candidates from market scan
    # STOCK_D is the weakest existing holding with a Margin of Safety of 20.0%
    # CHALLENGER has 21.0% (higher than 20.0%, but below the required 10% buffer hurdle: 20 * 1.10 = 22.0%)
    scored_candidates = [
        {"ticker": "STOCK_A", "margin_of_safety": 50.0},
        {"ticker": "STOCK_B", "margin_of_safety": 40.0},
        {"ticker": "STOCK_C", "margin_of_safety": 30.0},
        {"ticker": "STOCK_D", "margin_of_safety": 20.0}, # Weakest existing
        {"ticker": "CHALLENGER", "margin_of_safety": 21.0} # Minor improvement, fails buffer hurdle
    ]
    
    # 3. Sector mapping (all in different sectors to isolate the hysteresis test)
    sector_mapping = {
        "STOCK_A": "Sector_1",
        "STOCK_B": "Sector_2",
        "STOCK_C": "Sector_3",
        "STOCK_D": "Sector_4",
        "CHALLENGER": "Sector_5"
    }
    
    # 4. Run selection with 10% buffer hurdle
    selected = select_candidates_with_hysteresis_and_sector_cap(
        existing_tickers=existing_tickers,
        scored_candidates=scored_candidates,
        sector_mapping=sector_mapping,
        top_n=4,
        buffer_pct=0.10,
        max_per_sector=3
    )
    
    # 5. Assertions
    # STOCK_D should be retained despite the challenger having a slightly higher score
    assert "STOCK_D" in selected
    assert "CHALLENGER" not in selected
    assert len(selected) == 4
