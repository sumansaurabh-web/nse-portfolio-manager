def select_candidates_with_hysteresis_and_sector_cap(
    existing_tickers: list, 
    scored_candidates: list, 
    sector_mapping: dict,
    top_n: int = 20, 
    buffer_pct: float = 0.10,
    max_per_sector: int = 3
) -> list:
    """
    Selects top N candidates using hysteresis buffer and a relaxed sector cap 
    (max 3 stocks per sector) to protect against accidental industry over-concentration.
    """
    candidate_map = {item['ticker']: item for item in scored_candidates}
    
    # Track sector counts dynamically
    sector_counts = {}
    
    # 1. Process existing portfolio holdings first (applying hysteresis & sector limits)
    current_portfolio = []
    for ticker in existing_tickers:
        if ticker in candidate_map:
            current_portfolio.append(candidate_map[ticker].copy())
            
    current_portfolio = sorted(current_portfolio, key=lambda x: x.get('margin_of_safety', 0.0), reverse=True)
    
    active_portfolio = []
    for item in current_portfolio:
        sec = sector_mapping.get(item['ticker'], "Unknown")
        if len(active_portfolio) < top_n and sector_counts.get(sec, 0) < max_per_sector:
            active_portfolio.append(item)
            sector_counts[sec] = sector_counts.get(sec, 0) + 1
            
    # 2. Evaluate challengers not currently in the portfolio
    challengers = [
        item for item in scored_candidates 
        if item['ticker'] not in existing_tickers
    ]
    challengers = sorted(challengers, key=lambda x: x.get('margin_of_safety', 0.0), reverse=True)
    
    for challenger in challengers:
        sec = sector_mapping.get(challenger['ticker'], "Unknown")
        
        if len(active_portfolio) < top_n:
            if sector_counts.get(sec, 0) < max_per_sector:
                active_portfolio.append(challenger)
                sector_counts[sec] = sector_counts.get(sec, 0) + 1
        else:
            # Find the weakest existing holding
            weakest_existing = min(active_portfolio, key=lambda x: x.get('margin_of_safety', 0.0))
            weakest_score = weakest_existing.get('margin_of_safety', 0.0)
            challenger_score = challenger.get('margin_of_safety', 0.0)
            
            # Required hurdle rate to trigger a swap
            required_score = weakest_score * (1.0 + buffer_pct) if weakest_score > 0 else weakest_score + 5.0
            
            if challenger_score > required_score:
                weakest_sec = sector_mapping.get(weakest_existing['ticker'], "Unknown")
                
                # Check if replacing respects the sector cap
                if sec == weakest_sec or sector_counts.get(sec, 0) < max_per_sector:
                    active_portfolio.remove(weakest_existing)
                    sector_counts[weakest_sec] -= 1
                    
                    active_portfolio.append(challenger)
                    sector_counts[sec] = sector_counts.get(sec, 0) + 1
                    
    final_selection = active_portfolio[:top_n]
    return [item['ticker'] for item in final_selection]
