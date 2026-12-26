"""LangGraph flow: scope check -> classify -> route -> specialists -> answer.

A question can stop early in two ways: a refusal, or a request for product details.
"""

from typing import Any, Dict, List, Optional, TypedDict

from langgraph.graph import END, StateGraph

from app.agents import scope as scope_check
from app.agents.classifier import FormulationClassifier
from app.agents.router import JurisdictionRouter
from app.agents.specialists import AGENTS, named_provision_findings
from app.rag.corpus import find_provision, get_passage, with_official_text
from app.rag.search import HybridSearch
from app.rag.verifier import DPDPGuard

guard = DPDPGuard()
retriever = HybridSearch()
classifier = FormulationClassifier()
router = JurisdictionRouter()

NOTICE = "Information only, not legal advice. Please confirm with a registered patent agent or the authority before you act."


class AgentState(TypedDict, total=False):
    user_query: str
    user_answers: Optional[Dict[str, str]]
    forced_jurisdiction: Optional[str]
    scope: Dict[str, Any]
    refusal: Optional[Dict[str, Any]]
    classification: Dict[str, Any]
    routing: Dict[str, Any]
    target_agents: List[str]
    agent_outputs: Dict[str, List[Dict[str, Any]]]
    reasoning_trace: List[str]
    retrieved_chunks: List[Dict[str, Any]]
    sections: Dict[str, str]
    final_response: str
    citations: List[str]
    evidence: Dict[str, Any]
    escalate_to_human: bool
    needs_clarification: bool
    clarifying_questions: List[Dict[str, Any]]


def new_state(query: str, answers: Optional[Dict[str, str]] = None,
              jurisdiction: Optional[str] = None) -> AgentState:
    return AgentState(
        user_query=query, user_answers=answers, forced_jurisdiction=jurisdiction, scope={}, refusal=None,
        classification={}, routing={}, target_agents=[], agent_outputs={}, reasoning_trace=[],
        retrieved_chunks=[], sections={}, final_response="", citations=[], evidence={},
        escalate_to_human=False, needs_clarification=False, clarifying_questions=[],
    )


def _refusal(state: AgentState, info: Dict[str, Any], trace: str) -> Dict[str, Any]:
    lines = [f"**{info['title']}**", "", info["message"]]
    lines += [f"- {link}" for link in info.get("links", [])]
    return {
        "refusal": {k: info.get(k) for k in ("kind", "title", "message", "links")},
        "final_response": "\n".join(lines),
        "escalate_to_human": info["kind"] in {"not_covered", "unknown_provision", "no_finding"},
        "reasoning_trace": state["reasoning_trace"] + [trace],
    }


def scope_node(state: AgentState) -> Dict[str, Any]:
    query, hidden = guard.sanitize(state["user_query"])
    result = scope_check.assess(query)
    trace = [f"Privacy: hid {', '.join(hidden)}."] if hidden else []
    base = {"user_query": query, "scope": result, "reasoning_trace": state["reasoning_trace"] + trace}
    if result["decision"] == "refuse":
        return {**base, **_refusal({**state, **base}, result, f"Scope check: stopped ({result['kind']}).")}
    base["reasoning_trace"] = base["reasoning_trace"] + [
        f"Scope check: in scope. Topics: {', '.join(result['topics']) or 'product overview'}."]
    return base


def classification_node(state: AgentState) -> Dict[str, Any]:
    result = classifier.classify(state["user_query"], state.get("user_answers") or {})
    topics = set(state["scope"]["topics"])
    # Product type changes the answer only for patent, licensing and overview questions.
    depends_on_type = not topics or bool(topics & {"patent", "licensing"})
    only_abroad = str(state.get("forced_jurisdiction") or "").upper() == "INT"
    needs_type = (not result.is_definitive and depends_on_type and not only_abroad
                  and not state["scope"].get("provisions") and not topics & {"biodiversity", "advertising"})
    note = result.category.value if result.is_definitive else (
        "needs product details" if needs_type else "not needed for this question")
    return {
        "classification": result.model_dump(mode="json"),
        "needs_clarification": needs_type,
        "clarifying_questions": [q.model_dump() for q in result.clarifying_questions] if needs_type else [],
        "reasoning_trace": state["reasoning_trace"] + [f"Classifier: {note}."],
    }


def clarification_node(state: AgentState) -> Dict[str, Any]:
    return {
        "final_response": "I need a few details about the product, because the rules depend on its type.",
        "reasoning_trace": state["reasoning_trace"] + ["Paused: waiting for product details."],
    }


def routing_node(state: AgentState) -> Dict[str, Any]:
    named = sorted({p["jurisdiction"] for name in state["scope"].get("provisions", []) for p in find_provision(name)})
    decision = router.route(state["scope"]["topics"], named, state.get("forced_jurisdiction"))
    base = {
        "routing": decision.model_dump(mode="json"),
        "target_agents": decision.target_agents,
        "reasoning_trace": state["reasoning_trace"] + [
            f"Router: {decision.selected_track.value}. Agents: {', '.join(decision.target_agents) or 'none'}."],
    }
    if not decision.target_agents and not set(named) & set(decision.active_jurisdictions):
        other = "International" if "IN" in decision.active_jurisdictions else "India"
        return {**base, **_refusal({**state, **base}, {
            "kind": "switch_jurisdiction", "title": f"Switch to {other} for this question",
            "message": f"This question is about {'international' if other == 'International' else 'Indian'} rules. "
                       f"I keep the two apart so they are never mixed. Change the switch to {other} and ask again.",
        }, "Stopped: the question belongs to the other jurisdiction.")}
    return base


def _specialist(name: str):
    jurisdiction, agent = AGENTS[name]

    def node(state: AgentState) -> Dict[str, Any]:
        if name not in state["target_agents"]:
            return {}
        findings = agent(state["classification"].get("category", ""), state["user_query"], state["scope"]["topics"])
        return {
            "agent_outputs": {**state["agent_outputs"], name: findings},
            "reasoning_trace": state["reasoning_trace"] + [f"{name} ({jurisdiction}): {len(findings)} finding(s)."],
        }

    return node


def synthesis_node(state: AgentState) -> Dict[str, Any]:
    active = state["routing"]["active_jurisdictions"]
    by_jurisdiction: Dict[str, List[Dict[str, Any]]] = {j: [] for j in active}
    for name, findings in state["agent_outputs"].items():
        by_jurisdiction[AGENTS[name][0]].extend(findings)
    for j in active:
        cited = {s for f in by_jurisdiction[j] for s in f["sources"]}
        for f in named_provision_findings(state["scope"].get("provisions", []), j):
            if not set(f["sources"]) & cited:
                by_jurisdiction[j].append(f)

    all_findings = [f for j in active for f in by_jurisdiction[j]]
    if not all_findings:
        return _refusal(state, {
            "kind": "no_finding", "title": "I couldn't find a checked answer",
            "message": "My law files don't answer this question, so I won't guess. Try naming the product and what you "
                       "want to do with it, or ask a registered IP professional.",
        }, "Stopped: no finding with a source.")

    anchors = list(dict.fromkeys(s for f in all_findings for s in f["sources"]))
    cited = []
    for anchor in anchors:
        passage = get_passage(anchor)
        if passage is None:  # A finding without its source must never reach the user.
            raise LookupError(f"Finding cites a passage that is not in the corpus: {anchor}")
        cited.append({**with_official_text(passage), "role": "cited"})
    related = [
        {**with_official_text(p), "role": "related"}
        for j in active for p in retriever.retrieve(state["user_query"], j, top_k=3)
        if p["citation_anchor"] not in anchors
    ]

    sections = {
        j: "\n".join(f"• {f['text']} [{'; '.join(f['sources'])}]" for f in by_jurisdiction[j])
        for j in active if by_jurisdiction[j]
    }
    notes = []
    if state["scope"]["not_covered"]:
        notes.append(f"Not answered, because this law is not in my checked files yet: {', '.join(state['scope']['not_covered'])}.")
    if state["scope"].get("unknown_provisions"):
        notes.append(f"I could not confirm: {', '.join(state['scope']['unknown_provisions'])}.")

    rechecked = sum(1 for p in cited if p["last_checked"])
    evidence = {
        "cited": len(cited), "rechecked": rechecked,
        "label": f"{rechecked} of {len(cited)} cited rules rechecked against a current source",
        "notes": notes,
    }
    titles = {"IN": "India", "INT": "International"}
    body = [f"**{titles[j]}**\n{text}" for j, text in sections.items()]
    return {
        "sections": sections,
        "final_response": "\n\n".join(body + notes + [NOTICE]),
        "citations": anchors,
        "retrieved_chunks": cited + related,
        "evidence": evidence,
        "escalate_to_human": rechecked < len(cited) or bool(notes),
        "reasoning_trace": state["reasoning_trace"] + [f"Answer: {len(all_findings)} finding(s). {evidence['label']}."],
    }


def _stopped(state: AgentState) -> bool:
    return bool(state.get("refusal"))


builder = StateGraph(AgentState)
builder.add_node("scope_check", scope_node)
builder.add_node("classifier", classification_node)
builder.add_node("clarification_stop", clarification_node)
builder.add_node("router", routing_node)
for agent_name in AGENTS:
    builder.add_node(agent_name, _specialist(agent_name))
builder.add_node("synthesizer", synthesis_node)

builder.set_entry_point("scope_check")
builder.add_conditional_edges("scope_check", _stopped, {True: END, False: "classifier"})
builder.add_conditional_edges("classifier", lambda s: s["needs_clarification"],
                              {True: "clarification_stop", False: "router"})
builder.add_edge("clarification_stop", END)
order = [*AGENTS, "synthesizer"]
builder.add_conditional_edges("router", _stopped, {True: END, False: order[0]})
for current, following in zip(order, order[1:]):
    builder.add_edge(current, following)
builder.add_edge("synthesizer", END)

orchestration_graph = builder.compile()


def ask(query: str, answers: Optional[Dict[str, str]] = None, jurisdiction: Optional[str] = None) -> Dict[str, Any]:
    return orchestration_graph.invoke(new_state(query, answers, jurisdiction))
