"""LangGraph flow: scope check -> classify -> route -> specialists -> answer.

With a Groq key, one model reads the question first and another writes the answer (see understand.py and writer.py).
Without a key, or when a limit is reached, the prepared findings of the specialists are the answer.

A question can stop early in two ways: a refusal, or a request for product details.
"""

import logging
import os
from typing import Any, Dict, List, Optional, TypedDict

from langgraph.graph import END, StateGraph

from app.agents import scope as scope_check
from app.agents import saved_answers, writer
from app.agents.classifier import FormulationClassifier
from app.agents.router import JurisdictionRouter
from app.agents.specialists import AGENTS, named_provision_findings
from app.agents.understand import understand
from app.rag.corpus import find_provision, get_official, get_passage, with_official_text
from app.rag.search import HybridSearch
from app.rag.verifier import DPDPGuard
from app.services import llm

logger = logging.getLogger("ip_sakti")
last_removed: List[Dict[str, str]] = []  # only filled on the test app (DEV_TOOLS=1), for the evaluation page
guard = DPDPGuard()
retriever = HybridSearch()
classifier = FormulationClassifier()
router = JurisdictionRouter()

NOTICE = "Information only, not legal advice. Please confirm with a registered patent agent or the authority before you act."


class AgentState(TypedDict, total=False):
    user_query: str
    question: str  # as the person typed it
    user_answers: Optional[Dict[str, str]]
    forced_jurisdiction: Optional[str]
    note: Optional[Dict[str, Any]]  # what the first model understood
    scope: Dict[str, Any]
    refusal: Optional[Dict[str, Any]]
    classification: Dict[str, Any]
    routing: Dict[str, Any]
    target_agents: List[str]
    agent_outputs: Dict[str, List[Dict[str, Any]]]
    reasoning_trace: List[str]
    retrieved_chunks: List[Dict[str, Any]]
    sections: Dict[str, str]
    findings: Dict[str, List[Dict[str, Any]]]
    final_response: str
    citations: List[str]
    evidence: Dict[str, Any]
    escalate_to_human: bool
    needs_clarification: bool
    clarifying_questions: List[Dict[str, Any]]


def new_state(query: str, answers: Optional[Dict[str, str]] = None,
              jurisdiction: Optional[str] = None) -> AgentState:
    return AgentState(
        user_query=query, question=query, user_answers=answers, forced_jurisdiction=jurisdiction, note=None, scope={}, refusal=None,
        classification={}, routing={}, target_agents=[], agent_outputs={}, reasoning_trace=[],
        retrieved_chunks=[], sections={}, findings={}, final_response="", citations=[], evidence={},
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


def _with_note(result: Dict[str, Any], note: Dict[str, Any]) -> Dict[str, Any]:
    """The word rules decide first. The model can rescue a fair question that they missed, and can spot a medical one."""
    if result["decision"] == "refuse":
        if result["kind"] in {"out_of_scope", "needs_detail"} and note["intent"] == "law":
            return {"decision": "answer", "kind": "in_scope", "title": "", "message": "", "links": [],
                    "topics": note["topics"] or ["licensing"], "provisions": [], "unknown_provisions": [], "not_covered": []}
        # "Can I send research results to Japan?" is about Indian law, although it names another country.
        if result["kind"] == "not_covered" and result["missing"] == [scope_check.COUNTRY_RULES] and "biodiversity" in note["topics"]:
            return {"decision": "answer", "kind": "in_scope", "title": "", "message": "", "links": [], "topics": ["biodiversity"],
                    "provisions": [], "unknown_provisions": [], "not_covered": result["missing"]}
        return result
    return {**result, "topics": result["topics"] or note["topics"]}


def scope_node(state: AgentState) -> Dict[str, Any]:
    query, hidden = guard.sanitize(state["user_query"])
    trace = [f"Privacy: hid {', '.join(hidden)}."] if hidden else []
    note = None
    if saved := saved_answers.find(query, state.get("forced_jurisdiction")):
        note = saved["note"]
        trace.append("Common question: a saved answer is used.")
        query = note["english"]
    elif llm.configured():
        try:
            note = understand(query)
            if note["language"] != "en":
                trace.append(f"Understood as: {note['english']}")
                query = note["english"]
        except llm.LLMError as error:
            logger.warning("Question reader is off: %s", error)
    result = scope_check.assess(query)
    if note:
        result = _with_note(result, note)
    base = {"user_query": query, "note": note, "scope": result, "reasoning_trace": state["reasoning_trace"] + trace}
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
                  and (state["note"] or {}).get("depends_on_product_type", True)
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
    named = sorted({p["jurisdiction"] for name in state["scope"].get("provisions", []) for p in find_provision(name, state["user_query"])})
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


def _source_passages(state: AgentState, jurisdiction: str, findings: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """What the writer may use: search results first, mixed with the sources of the prepared findings."""
    queries = [state["user_query"], *(state["note"] or {}).get("searches", [])]
    found = retriever.passages(queries, jurisdiction, top_k=9)
    prepared = []
    for anchor in dict.fromkeys(s for f in findings for s in f["sources"]):
        # A long section of the law goes to the writer in its parts, so that nothing is cut off.
        prepared += [p for p in retriever.by_id.values() if p["citation_anchor"] == anchor
                     and (p["kind"] == "summary" or not get_passage(anchor))]
    mixed = []
    for n in range(max(len(found), len(prepared))):
        mixed += prepared[n:n + 1] + found[n:n + 1]
    return mixed


def _write_answer(state: AgentState, by_jurisdiction: Dict[str, List[Dict[str, Any]]]) -> Dict[str, Any]:
    """Replaces the prepared findings with checked sentences from the model, one jurisdiction at a time."""
    info = {"written_by": "prepared", "removed": 0, "notes": []}
    if saved := saved_answers.find(state["question"], state.get("forced_jurisdiction")):
        by_jurisdiction.update(saved["findings"])
        return {**info, "written_by": "model", "saved": True}
    if not (llm.configured() and state["note"]):
        return info
    last_removed.clear()
    for j, prepared in by_jurisdiction.items():
        try:
            answer = writer.write(state["user_query"], _source_passages(state, j, prepared), [f["text"] for f in prepared])
        except llm.LLMError as error:
            logger.warning("Answer writer is off: %s", error)
            info["busy"] = True
            continue
        info["removed"] += len(answer["removed"])
        if os.getenv("DEV_TOOLS") == "1":
            last_removed[:] = answer["removed"]
        if answer["findings"]:
            if answer["answers_directly"] or not prepared:
                by_jurisdiction[j] = answer["findings"]
            else:  # the main point failed the check, so the prepared answer stays first and the rest adds to it
                known = {s for f in prepared for s in f["sources"]}
                known |= {o for s in known for o in (get_passage(s) or {}).get("official", [])}
                extra = [f for f in answer["findings"] if not set(f["sources"]) & known]
                if not extra:
                    continue
                by_jurisdiction[j] = prepared + extra
                info["written_by"] = "prepared and model"
                continue
            info["written_by"] = "model"
            if answer["not_answered"]:
                info["notes"].append(f"Not answered by my law files: {answer['not_answered'].rstrip('.')}.")
    return info


def synthesis_node(state: AgentState) -> Dict[str, Any]:
    active = state["routing"]["active_jurisdictions"]
    by_jurisdiction: Dict[str, List[Dict[str, Any]]] = {j: [] for j in active}
    for name, findings in state["agent_outputs"].items():
        by_jurisdiction[AGENTS[name][0]].extend(findings)
    for j in active:
        cited = {s for f in by_jurisdiction[j] for s in f["sources"]}
        for f in named_provision_findings(state["scope"].get("provisions", []), j, state["user_query"]):
            if not set(f["sources"]) & cited:
                by_jurisdiction[j].append(f)

    written = _write_answer(state, by_jurisdiction)
    all_findings = [f for j in active for f in by_jurisdiction[j]]
    if not all_findings and written.get("busy"):
        return _refusal(state, {
            "kind": "busy", "title": "Many people are asking right now",
            "message": "The free AI limit is used up for the moment, and I have no prepared answer for this question. Please ask again in a minute.",
        }, "Stopped: the AI limit is used up.")
    if not all_findings:
        return _refusal(state, {
            "kind": "no_finding", "title": "I couldn't find a checked answer",
            "message": "My law files don't answer this question, so I won't guess. Try naming the product and what you "
                       "want to do with it, or ask a registered IP professional.",
        }, "Stopped: no finding with a source.")

    anchors = list(dict.fromkeys(s for f in all_findings for s in f["sources"]))
    cited = []
    for anchor in anchors:
        passage = get_passage(anchor) or get_official(anchor)
        if passage is None:  # A finding without its source must never reach the user.
            raise LookupError(f"Finding cites a passage that is not in the corpus: {anchor}")
        quotes = [q["quote"] for f in all_findings for q in f.get("quotes", []) if q["anchor"] == anchor]
        cited.append({**with_official_text(passage), "role": "cited", "quotes": quotes})
    related = [
        {**with_official_text(p), "role": "related"}
        for j in active for p in retriever.retrieve(state["user_query"], j, top_k=3)
        if p["citation_anchor"] not in anchors
    ]

    sections = {
        j: "\n".join(f"• {f['text']} [{'; '.join(f['sources'])}]" for f in by_jurisdiction[j])
        for j in active if by_jurisdiction[j]
    }
    notes = list(written["notes"])
    if state["scope"]["not_covered"]:
        notes.append(f"Not answered, because this law is not in my checked files yet: {', '.join(state['scope']['not_covered'])}.")
    if state["scope"].get("unknown_provisions"):
        notes.append(f"I could not confirm: {', '.join(state['scope']['unknown_provisions'])}.")

    rechecked = sum(1 for p in cited if p["last_checked"] or p["kind"] == "official")
    evidence = {
        "cited": len(cited), "rechecked": rechecked,
        "label": f"{rechecked} of {len(cited)} cited rules rechecked against a current source",
        "notes": notes, "written_by": written["written_by"], "sentences_removed": written["removed"],
    }
    if written["written_by"] != "prepared":
        evidence["label"] = "Written with AI. Each point was checked against the words of its source"
        if written.get("saved"):
            evidence["label"] += ". Saved answer to a common question"
        if written["removed"]:
            evidence["label"] += f"; {written['removed']} more could not be proved and was left out"
    titles = {"IN": "India", "INT": "International"}
    body = [f"**{titles[j]}**\n{text}" for j, text in sections.items()]
    return {
        "sections": sections,
        "findings": by_jurisdiction,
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
