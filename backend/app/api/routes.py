import asyncio
import json
import logging
import os
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.agents.graph import ask, guard, new_state, orchestration_graph, retriever
from app.agents.specialists import AGENTS
from app.passport import engine as passport_engine, facts as passport_facts, reader as passport_reader
from app.rag.corpus import load_official, load_passages
from app.evaluation.compare_search import compare
from app.rag.vector_store import StoreError
from app.evaluation import check_answers, read_products
from app.services import llm, setup_check
from app.services.bhashini import SUPPORTED_LANGUAGES, BhashiniService
from app.services.embeddings import EmbeddingError

logger = logging.getLogger("ip_sakti")
router = APIRouter(prefix="/api", tags=["IP-SAKTI Core"])
bhashini_service = BhashiniService()


class AnalysisRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    user_answers: Optional[Dict[str, str]] = None
    forced_jurisdiction: Optional[str] = Field(default=None, description="'IN', 'INT' or 'DUAL'")


class AnalysisResponse(BaseModel):
    status: str = Field(description="'completed', 'refused' or 'clarification_required'")
    needs_clarification: bool
    clarifying_questions: List[Dict[str, Any]]
    refusal: Optional[Dict[str, Any]]
    question_language: str = Field(default="en", description="Language the person wrote in")
    category: str
    jurisdiction_track: str
    active_jurisdictions: List[str]
    sections: Dict[str, str]
    final_response: str
    citations: List[str]
    retrieved_chunks: List[Dict[str, Any]]
    evidence: Dict[str, Any]
    escalate_to_human: bool
    pipeline: Dict[str, Any]


class EscalationRequest(BaseModel):
    user_query: str
    product_category: str
    applicant_name: str
    contact_email: str
    notes: Optional[str] = None
    citations: List[str] = Field(default_factory=list)


class EscalationResponse(BaseModel):
    docket_id: str
    status: str
    message: str
    timestamp: str
    briefing_dossier: str


class TranslationRequest(BaseModel):
    text: str
    target_language: str


class TranslationResponse(BaseModel):
    translated_text: str
    translated: bool
    target_language: str
    language_name: str


class ProductDescription(BaseModel):
    description: str = Field(..., min_length=3, max_length=1500)


class PassportRequest(BaseModel):
    facts: Dict[str, str]
    turnover_crore: Optional[float] = Field(default=None, ge=0, le=1_000_000, description="Yearly turnover, in crore rupees")
    sales_crore: Optional[float] = Field(default=None, ge=0, le=1_000_000, description="Yearly sales of the product at the factory price, in crore rupees")


def _present(state: Dict[str, Any]) -> Dict[str, Any]:
    classification, routing = state.get("classification") or {}, state.get("routing") or {}
    status = ("refused" if state.get("refusal")
              else "clarification_required" if state.get("needs_clarification") else "completed")
    known_type = classification.get("is_definitive")
    return AnalysisResponse(
        status=status,
        needs_clarification=state.get("needs_clarification", False),
        clarifying_questions=state.get("clarifying_questions", []),
        refusal=state.get("refusal"),
        question_language=(state.get("note") or {}).get("language", "en"),
        category=classification["category"] if known_type else "Not specified",
        jurisdiction_track=routing.get("selected_track", ""),
        active_jurisdictions=routing.get("active_jurisdictions", []),
        sections=state.get("sections", {}),
        final_response=state.get("final_response", ""),
        citations=state.get("citations", []),
        retrieved_chunks=state.get("retrieved_chunks", []),
        evidence=state.get("evidence", {}),
        escalate_to_human=state.get("escalate_to_human", False),
        pipeline={
            "target_agents": state.get("target_agents", []),
            "reasoning_trace": state.get("reasoning_trace", []),
            "classification": classification,
            "routing": routing,
        },
    ).model_dump()


@router.get("/health")
def health_check():
    passages = load_passages()
    return {
        "status": "healthy",
        "version": "2.0.0-dev",
        "passages": len(passages),
        "passages_rechecked": sum(1 for p in passages if p["last_checked"]),
        "official_passages": len(load_official()),
        "search": retriever.status,
        "answers": "AI with law check" if llm.configured() else "prepared",
        "translation_configured": bhashini_service.configured,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def _test_app_only() -> None:
    """These pages call paid services, so they exist only where DEV_TOOLS=1 (never on the live site)."""
    if os.getenv("DEV_TOOLS") != "1":
        raise HTTPException(status_code=404, detail="Not Found")


@router.get("/dev/setup-check")
def dev_setup_check():
    _test_app_only()
    return setup_check.run()


@router.get("/dev/compare-search")
def dev_compare_search():
    _test_app_only()
    try:
        return compare()
    except (EmbeddingError, StoreError) as error:
        raise HTTPException(status_code=503, detail=str(error))


@router.get("/dev/check-answers")
def dev_check_answers(only: str = "", restart: bool = False):
    _test_app_only()
    return check_answers.status(only, restart)


@router.get("/dev/read-products")
def dev_read_products():
    """Checks that the AI reads product descriptions correctly and never guesses."""
    _test_app_only()
    return read_products.run()


@router.get("/dev/make-saved-answers")
def dev_make_saved_answers(redo: str = ""):
    _test_app_only()
    return check_answers.make_saved(redo)


@router.get("/dev/translate")
def dev_translate(lang: str = "hi", passport: bool = False):
    """Translates real answers, so that a speaker of the language can review them."""
    _test_app_only()
    if passport:
        page = passport_engine.build({"use": "medicine", "recipe": "own_known", "process": "hydroalcohol", "same_use": "same", "e1": "poison",
                                      "applicant": "indian", "plants": "farm", "special": "no", "patent": "yes", "evidence": "no"}, 20, 20)
        texts = {s["id"]: "\n".join(p["text"] for p in s["points"]) for s in page["sections"]}
        return {id: dict(zip(("result", "translated"), bhashini_service.translate(text, lang))) for id, text in texts.items()}
    questions = ["Can I patent classical Triphala Churna?", "Can I advertise that my churna cures diabetes?",
                 "What benefit sharing rate applies to an ayurvedic company with 20 crore turnover?",
                 "I am an Indian startup. Which NBA form do I file before my herbal patent is granted?"]
    out = []
    for question in questions:
        for text in ask(question)["sections"].values():
            result, translated = bhashini_service.translate(text, lang)
            out.append({"english": text, "result": result, "translated": translated})
    return out


@router.get("/passport/questions")
def passport_questions():
    return {"questions": passport_facts.QUESTIONS}


@router.post("/passport/read")
def passport_read(payload: ProductDescription):
    """Suggests the facts from a description. Nothing is stored."""
    text, _ = guard.sanitize(payload.description)
    return passport_reader.read(text)


@router.post("/passport")
def passport(payload: PassportRequest):
    if payload.turnover_crore is not None and payload.sales_crore is not None and payload.sales_crore > payload.turnover_crore:
        raise HTTPException(status_code=400, detail="Sales of the product can't be more than the yearly turnover.")
    return passport_engine.build(payload.facts, payload.turnover_crore, payload.sales_crore)


@router.post("/analyze", response_model=AnalysisResponse)
def analyze_formulation(payload: AnalysisRequest):
    try:
        return _present(ask(payload.query, payload.user_answers, payload.forced_jurisdiction))
    except Exception:
        logger.exception("Analysis failed")
        raise HTTPException(status_code=500, detail="The analysis failed. Please try again.")


@router.post("/query", response_model=AnalysisResponse)
def query_formulation(payload: AnalysisRequest):
    return analyze_formulation(payload)


STEP_NAMES = {
    "scope_check": "scope", "classifier": "classify", "router": "route",
    "synthesizer": "synthesis", "clarification_stop": "clarify",
}


@router.post("/analyze/stream")
async def analyze_formulation_stream(payload: AnalysisRequest):
    """Server-sent events: one per finished step, then the full result."""

    async def events():
        def send(data: Dict[str, Any]) -> str:
            return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"

        state: Dict[str, Any] = dict(
            new_state(payload.query, payload.user_answers, payload.forced_jurisdiction))
        try:
            yield send({"event": "start"})
            async for output in orchestration_graph.astream(dict(state)):
                for node, update in output.items():
                    if node in AGENTS and node not in state["target_agents"]:
                        continue  # this specialist was not needed
                    state.update(update or {})
                    yield send({
                        "event": "node_complete",
                        "node": STEP_NAMES.get(node, node),
                        "reasoning_trace": state["reasoning_trace"],
                        "target_agents": state["target_agents"],
                    })
                    await asyncio.sleep(0.15)  # lets the user follow the steps
            result = _present(state)
            if result["needs_clarification"]:
                yield send({"event": "clarification", "questions": result["clarifying_questions"],
                            "pipeline": result["pipeline"]})
            else:
                yield send({"event": "complete", "result": result})
        except Exception:
            logger.exception("Streaming analysis failed")
            yield send({"event": "error", "message": "The analysis failed. Please try again."})

    return StreamingResponse(
        events(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/escalate", response_model=EscalationResponse)
def prepare_expert_summary(payload: EscalationRequest):
    """Creates a summary to take to an expert. It is not stored or sent anywhere."""
    docket_id = f"DRAFT-{uuid.uuid4().hex[:8].upper()}"
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    sources = "\n".join(f"   - {c}" for c in payload.citations) or "   - None: the assistant did not give an answer"
    dossier = f"""IP-SAKTI SAHAYAK: SUMMARY FOR AN EXPERT ({docket_id})
Prepared {timestamp}. This is a draft made by software. It has not been sent to anyone.

1. CONTACT
   Name : {payload.applicant_name}
   Email: {payload.contact_email}

2. QUESTION
   {payload.user_query}
   Product type: {payload.product_category}
   Notes: {payload.notes or "None"}

3. SOURCES THE ASSISTANT USED
{sources}

4. PLEASE CHECK
   [ ] Is the product type right?
   [ ] Do the patent exclusions in section 3 of the Patents Act apply?
   [ ] Which NBA step applies: Form 8 (Indian applicant) or Form 7 (foreign applicant)?
   [ ] Is Form 9 approval or notice to the State Biodiversity Board needed before sale?
   [ ] Are the product claims safe under the 1954 advertising Act?

Information only, not legal advice.
"""
    return EscalationResponse(
        docket_id=docket_id, status="DRAFT",
        message="Summary created. It has not been sent. Download it and share it with an expert.",
        timestamp=timestamp, briefing_dossier=dossier,
    )


@router.get("/languages")
def get_supported_languages():
    return {"languages": SUPPORTED_LANGUAGES}


@router.post("/translate", response_model=TranslationResponse)
def translate_content(payload: TranslationRequest):
    if payload.target_language not in SUPPORTED_LANGUAGES:
        raise HTTPException(status_code=400, detail=f"Language '{payload.target_language}' is not supported.")
    text, translated = bhashini_service.translate(payload.text, payload.target_language)
    return TranslationResponse(
        translated_text=text, translated=translated, target_language=payload.target_language,
        language_name=SUPPORTED_LANGUAGES[payload.target_language],
    )
