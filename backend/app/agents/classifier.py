import re
from enum import Enum
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field


class FormulationCategory(str, Enum):
    CLASSICAL = "Classical / Generic ASU"
    PATENT_PROPRIETARY = "Patent or Proprietary (P&P) ASU"
    PHYTOPHARMACEUTICAL = "Phytopharmaceutical Drug"
    AYURVEDA_AAHAR = "Ayurveda-Aahar (Nutraceutical)"
    COSMETIC = "Ayurvedic Cosmetic"
    UNCERTAIN = "Needs Clarification"


class ClarifyingQuestion(BaseModel):
    question_id: str
    question: str
    options: List[str]
    legal_rationale: str


class ClassificationResult(BaseModel):
    category: FormulationCategory
    is_definitive: bool
    rationale: str
    clarifying_questions: List[ClarifyingQuestion] = Field(default_factory=list)


# -------------------------------------------------------------
# Canonical Clarifying Questions (Problem Statement Decision Gate)
# -------------------------------------------------------------
CANONICAL_QUESTIONS = [
    ClarifyingQuestion(
        question_id="Q1_CLASSICAL_SOURCE",
        question="Is this exact formulation and method directly drawn from a First Schedule authoritative text (e.g., Charaka Samhita, Sharangadhara, Sahasrayogam)?",
        options=[
            "Yes, identical classical recipe",
            "No, modified ratio / modern combination",
        ],
        legal_rationale="Classical recipes count as traditional knowledge, which Section 3(p) excludes from patents.",
    ),
    ClarifyingQuestion(
        question_id="Q2_EXTRACTION_DEPTH",
        question="What is the nature of the active formulation?",
        options=[
            "Whole herb / Traditional aqueous extract (Kwatha, Asava, Swarasa)",
            "Purified, standardized fraction with quantified marker compounds (HPLC/LC-MS)",
        ],
        legal_rationale="Purified fractions are treated as phytopharmaceuticals, so they follow a different approval route and may be patentable.",
    ),
    ClarifyingQuestion(
        question_id="Q3_INTENDED_USE",
        question="What is the commercial intended use and claim of the product?",
        options=[
            "Therapeutic medicine (cure, mitigation, or treatment of disease)",
            "Nutritional supplement / Daily wellness without disease claims",
            "Topical skin, hair, or oral hygiene (Cosmetic)",
        ],
        legal_rationale="Therapeutic claims require AYUSH/CDSCO drug licensing, whereas health supplements fall under FSSAI Ayurveda-Aahar Regulations, 2022.",
    ),
]


class FormulationClassifier:
    """
    Deterministic diagnostic gate executing heuristic keyword screening
    and triage routing before vector retrieval.
    """

    def __init__(self):
        # Lexical pattern triggers
        self.classical_keywords = [
            r"charak",
            r"sushrut",
            r"ashtang",
            r"sahasrayogam",
            r"sharangadhar",
            r"bhavaprakash",
            r"first schedule",
            r"classical",
            r"churna",
            r"kwatha",
            r"arishta",
            r"asava",
            r"bhasma",
            r"taila",
            r"ghrita",
            r"lehyam",
        ]
        self.phyto_keywords = [
            r"phytopharmaceutical",
            r"standardized fraction",
            r"isolated fraction",
            r"marker compound",
            r"bioactive isolate",
            r"hplc fingerprint",
            r"purified extract",
            r"chromatographic",
            r"withanolide a",
            r"curcuminoid fraction",
        ]
        self.aahar_keywords = [
            r"ayurveda aahar",
            r"ayurvedic food",
            r"nutraceutical",
            r"dietary supplement",
            r"health drink",
            r"herbal tea",
            r"wellness tea",
            r"fssai",
            r"energy bar",
            r"candy",
        ]
        self.cosmetic_keywords = [
            r"cream",
            r"lotion",
            r"face wash",
            r"hair oil",
            r"lip balm",
            r"soap",
            r"cosmetic",
            r"skin care",
            r"shampoo",
            r"sunscreen",
        ]

    def _matches_any(self, patterns: List[str], text: str) -> bool:
        return any(re.search(p, text, re.IGNORECASE) for p in patterns)

    def classify(
        self, user_query: str, user_answers: Optional[Dict[str, str]] = None
    ) -> ClassificationResult:
        """
        Evaluates input text and optional clarifying answers to categorize the AYUSH formulation.
        """
        answers = user_answers or {}
        text = user_query.strip()

        # Step 1: Evaluate explicit questionnaire answers if provided
        if answers.get("Q1_CLASSICAL_SOURCE") == "Yes, identical classical recipe":
            return self._build_result(
                category=FormulationCategory.CLASSICAL,
                is_definitive=True,
                rationale="User confirmed the formulation is sourced directly from a First Schedule authoritative text.",
            )

        if (
            answers.get("Q2_EXTRACTION_DEPTH")
            == "Purified, standardized fraction with quantified marker compounds (HPLC/LC-MS)"
        ):
            return self._build_result(
                category=FormulationCategory.PHYTOPHARMACEUTICAL,
                is_definitive=True,
                rationale="User identified the product as an isolated, standardized botanical fraction governed as a phytopharmaceutical.",
            )

        if (
            answers.get("Q3_INTENDED_USE")
            == "Nutritional supplement / Daily wellness without disease claims"
        ):
            return self._build_result(
                category=FormulationCategory.AYURVEDA_AAHAR,
                is_definitive=True,
                rationale="User confirmed non-medicinal nutritional supplement positioning under FSSAI Ayurveda-Aahar Regulations.",
            )

        if (
            answers.get("Q3_INTENDED_USE")
            == "Topical skin, hair, or oral hygiene (Cosmetic)"
        ):
            return self._build_result(
                category=FormulationCategory.COSMETIC,
                is_definitive=True,
                rationale="User specified topical aesthetic application governed under D&C Act Schedule S cosmetic standards.",
            )

        if (
            answers.get("Q3_INTENDED_USE")
            == "Therapeutic medicine (cure, mitigation, or treatment of disease)"
            and answers.get("Q1_CLASSICAL_SOURCE")
            == "No, modified ratio / modern combination"
        ):
            return self._build_result(
                category=FormulationCategory.PATENT_PROPRIETARY,
                is_definitive=True,
                rationale="Identified as a modern therapeutic combination governed as a Patent & Proprietary (P&P) ASU medicine.",
            )

        # Step 2: Direct heuristic screening from query text
        if self._matches_any(self.phyto_keywords, text):
            return self._build_result(
                category=FormulationCategory.PHYTOPHARMACEUTICAL,
                is_definitive=True,
                rationale="Query specifically describes purified/standardized fractions or chromatographic markers.",
            )

        if self._matches_any(self.aahar_keywords, text):
            return self._build_result(
                category=FormulationCategory.AYURVEDA_AAHAR,
                is_definitive=True,
                rationale="Query references food, beverage, or FSSAI nutraceutical product positioning.",
            )

        if self._matches_any(self.cosmetic_keywords, text):
            return self._build_result(
                category=FormulationCategory.COSMETIC,
                is_definitive=True,
                rationale="Query indicates topical aesthetic or cosmetic hygiene application.",
            )

        if self._matches_any(self.classical_keywords, text):
            return self._build_result(
                category=FormulationCategory.CLASSICAL,
                is_definitive=True,
                rationale="Query directly references classical texts, traditional galenicals (kwatha/churna), or generic Ayurvedic terminology.",
            )

        if re.search(r"\b(blend(ed)?|mix(ed)?|combin(ed|e))\b.*\b(herbs?|plants?|ingredients|extracts?)\b", text, re.IGNORECASE):
            return self._build_result(
                category=FormulationCategory.PATENT_PROPRIETARY,
                is_definitive=True,
                rationale="The person mixed the ingredients, so it is a new combination and not a recipe from a classical text.",
            )

        # Step 3: Ambiguous or Under-specified Query -> Trigger Clarifying Questions
        return ClassificationResult(
            category=FormulationCategory.UNCERTAIN,
            is_definitive=False,
            rationale="Query lacks sufficient regulatory specifics (authoritative text status, extraction level, or intended therapeutic claim).",
            clarifying_questions=CANONICAL_QUESTIONS,
        )

    def _build_result(
        self,
        category: FormulationCategory,
        is_definitive: bool,
        rationale: str,
    ) -> ClassificationResult:
        return ClassificationResult(
            category=category,
            is_definitive=is_definitive,
            rationale=rationale,
            clarifying_questions=[],
        )
