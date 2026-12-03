"""Optional LangGraph wrapper. Linear execution stays available without this dependency.

The extension owns revision/version persistence in SQLite. LangGraph is not claimed to
have an autonomous grading or checkpoint capability that this small wrapper does not use.
"""
from typing import TypedDict


class State(TypedDict,total=False):
    request: dict
    report: dict


async def assess_with_graph(service,request):
    try:
        from langgraph.graph import StateGraph, START, END
    except ImportError as exc:
        raise ValueError("LangGraph 모드를 사용하려면 requirements-langgraph.txt를 설치하세요.") from exc

    async def analyze(state):
        return {"report":await service.assess(**state["request"])}

    graph=StateGraph(State)
    graph.add_node("retrieve_analyze_validate_store",analyze)
    graph.add_edge(START,"retrieve_analyze_validate_store")
    graph.add_edge("retrieve_analyze_validate_store",END)
    output=await graph.compile().ainvoke({"request":request})
    return output["report"]
