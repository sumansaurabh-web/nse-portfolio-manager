from langgraph.graph import StateGraph, START, END
from agent_system.state import PortfolioState
from agent_system.agents import (
    screener_node,
    valuation_node,
    technical_analyst_node,
    macro_news_agent_node,
    risk_management_node,
    portfolio_selection_node
)
from agent_system.persistence import save_run_to_sqlite, send_email_notification

def database_persistence_node(state: PortfolioState):
    """LangGraph node that triggers database saving."""
    save_run_to_sqlite(state)
    return {
        "messages": state["messages"] + ["Portfolio state successfully saved to SQLite database."]
    }

def email_notification_node(state: PortfolioState):
    """LangGraph node that triggers email notifications."""
    send_email_notification(state)
    return {
        "messages": state["messages"] + ["Email notification dispatch triggered."]
    }

workflow = StateGraph(PortfolioState)

workflow.add_node("screener", screener_node)
workflow.add_node("valuation", valuation_node)
workflow.add_node("technical_analyst", technical_analyst_node)
workflow.add_node("macro_news", macro_news_agent_node)
workflow.add_node("risk_management", risk_management_node)
workflow.add_node("portfolio_selection", portfolio_selection_node)
workflow.add_node("persistence", database_persistence_node)
workflow.add_node("email_notification", email_notification_node)

workflow.add_edge(START, "screener")
workflow.add_edge("screener", "valuation")
workflow.add_edge("valuation", "technical_analyst")
workflow.add_edge("technical_analyst", "macro_news")
workflow.add_edge("macro_news", "risk_management")
workflow.add_edge("risk_management", "portfolio_selection")
workflow.add_edge("portfolio_selection", "persistence")
workflow.add_edge("persistence", "email_notification")
workflow.add_edge("email_notification", END)

app = workflow.compile()
