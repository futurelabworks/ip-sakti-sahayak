"""Decides whether a question can be answered from the checked law files.

It runs before anything else, so an unrelated question never reaches the agents.
"""

import re
from typing import Any, Dict, List

from app.rag.corpus import find_provision, named_provisions


def _any(patterns: List[str], text: str) -> bool:
    return any(re.search(p, text, re.IGNORECASE) for p in patterns)


# Words that place a question in the Ayurveda or herbal product world.
PRODUCT = [
    r"\bayur\w*", r"\bayush\b", r"\bherb(s|al)?\b", r"\bpolyherbal\b", r"\bsiddha\b", r"\bunani\b",
    r"\b(churna|kwatha?|arishta|asava|bhasma|taila|ghrita|lehyam?|vati|guggul|rasayana)\b",
    r"\b(ashwagandha|withania|tulsi|ocimum|triphala|turmeric|curcum\w*|neem|giloy|brahmi|shatavari|"
    r"chyawanprash|bhringraj|kumkumadi|piperine|withanolides?|sitopaladi|bakuchi|amla|moringa)\b",
    r"\b(charaka?|sushruta|sharangadhara|sahasrayogam|bhavaprakasha|samhita|first schedule)\b",
    r"\b(phytopharmaceuticals?|botanical|medicinal plants?|plant extracts?|nutraceuticals?)\b",
    r"\b(vaidya|vaid|hakim)\b", r"\btraditional (knowledge|medicine|formulation)\b",
    r"आयुर्वेद|जड़ी|औषध|चूर्ण|काढ़ा|च्यवनप्राश|अश्वगंधा|त्रिफला|तुलसी|हर्बल",
]
# Terms so specific to this tool that they need no product beside them.
LAW = [
    r"\b(biodiversity|biological (diversity|resources?)|benefit[- ]sharing|nba|sbb|tkdl|gratk|nagoya)\b",
    r"\bmagic remedies\b", r"\btraditional knowledge\b", r"\bgenetic resources?\b",
    r"\b(patents|biological diversity|drugs and cosmetics) (act|rules)\b", r"\btrips\b", r"\bnormally traded\b",
]
GENERIC_LEGAL = [
    r"\bpatent\w*", r"\btrade ?marks?\b", r"\blicen[cs]\w*", r"\bregist\w*", r"\bexport\w*", r"\bregulat\w*",
    r"\badverti[sz]\w*", r"\blabel\w*", r"\bcompliance\b", r"\bintellectual property\b", r"\bipr?\b",
    r"\bcopyright\b", r"\bfssai\b", r"पेटेंट|लाइसेंस|ट्रेडमार्क|पंजीकरण|निर्यात|विज्ञापन",
]
MEDICAL = [
    r"\b(what|which|best|any|suggest|recommend)\b.*\b(medicine|remedy|remedies|herb|herbs|churna|treatment|tablet)\b.*\b(for|to (treat|cure|reduce))\b",
    r"\b(should|can|may) (i|we|my \w+|he|she) (take|eat|drink|stop taking)\b",
    r"\bhow (much|many)\b.*\b(take|eat|drink|dose|dosage)\b", r"\b(dose|dosage)\b.*\bfor (me|my|a child|adults?)\b",
    r"\bhow (do|can|to) (i |we )?(cure|treat|get rid of)\b",
]
BUSINESS_INTENT = GENERIC_LEGAL + LAW + [
    r"\bsell\w*", r"\bmanufactur\w*", r"\bmarket\w*", r"\bclaims?\b", r"\bapproval\b", r"\bpermission\b",
    r"\blaunch\w*", r"\bcommercial\w*", r"\blegal\w*",
]

# Topics the checked files can answer.
TOPICS = {
    "patent": [
        r"\bpatent\w*", r"\bprior art\b", r"\binventi\w+", r"\bsynerg\w+", r"\badmixture\b", r"पेटेंट",
        r"\bsection 3\s*\(", r"\bform 27\b", r"\bform 18a\b", r"\bprotect\b.*\b(formula\w*|recipe|invention|extract)\b",
    ],
    "biodiversity": [
        r"\bbiodiversity\b", r"\bbiological (diversity|resources?)\b", r"\bbenefit[- ]sharing\b", r"\b(nba|sbb|abs)\b",
        r"\bform (iii|3|7|8|9)\b", r"\bwild\b", r"\bforest\b", r"\bfarm\w*", r"\bpermission\b", r"\bsourc(e|ed|ing)\b", r"\bcultivat\w+",
        r"\bex-factory\b", r"\bnormally traded\b", r"\bresearch (results?|findings|data)\b", r"\bresults? of (my|our|the) research\b",
    ],
    "advertising": [
        r"\badverti[sz]\w*", r"\bads?\b", r"\bpromot\w+", r"\bmagic remedies\b", r"\brule 170\b", r"विज्ञापन",
        r"\b(claim|say|write|print)\b.*\b(cure[sd]?|treat(s|ed|ment)?|heal(s|ed)?|prevents?)\b",
        r"\b(disease|treatment|cure|health) claims?\b",
    ],
    "licensing": [
        r"\blicen[cs]\w*", r"\bmanufactur\w*", r"\brule 158b\b", r"\bfssai\b", r"\bsafety\b", r"\beffectiveness\b",
        r"\bclinical trials?\b", r"\bsell\w*", r"\bregulatory (pathway|route|category)\b", r"\bsynthetic vitamins?\b",
        r"\blabel\w*", r"\bcdsco\b", r"लाइसेंस",
    ],
    "international": [
        r"\b(wipo|gratk|nagoya|trips)\b", r"\bexport\w*", r"\b(abroad|overseas|international|foreign (market|patent|countr\w+))\b",
        r"\b(usa|u\.s\.a?\.?|united states|america|fda|dshea)\b", r"\bcountry of origin\b", r"निर्यात",
    ],
}
# Case matters here: 'US' is a country, 'us' is not.
US_MARKET = re.compile(r"\bUS\b|\b(?i:usa|u\.s\.|united states|america|fda|dshea)\b")

# Real topics in the problem statement whose law is not loaded yet.
OTHER_COUNTRY = (
    r"\b(europ\w+|german\w*|france|french|italy|spain|netherlands|uk|united kingdom|britain|canada|australia|japan\w*|"
    r"china|chinese|singapore|malaysia|sri lanka|nepal|russia\w*|brazil|south africa|uae|dubai|saudi arabia|gulf)\b"
)
COUNTRY_RULES = "That country's own product rules"
NOT_COVERED = [
    (COUNTRY_RULES, [OTHER_COUNTRY, r"\bEU\b", r"\bthmpd\b", r"\bema\b"], "https://www.wipo.int"),
    ("Trade marks", [r"\btrade ?marks?\b", r"\bbrand name\b", r"\blogo\b", r"\btm-a\b", r"ट्रेडमार्क"], "https://ipindia.gov.in"),
    ("Geographical indications", [r"\bgeographical indications?\b", r"\bgi (tag|registration)\b"], "https://ipindia.gov.in"),
    ("Industrial designs", [r"\bindustrial designs?\b", r"\bdesigns? (act|registration)\b", r"\bregister\b.*\bdesign\b", r"\bbottle (shape|design)\b"], "https://ipindia.gov.in"),
    ("Copyright", [r"\bcopyright\b"], "https://copyright.gov.in"),
    ("Plant varieties", [r"\bplant variet(y|ies)\b", r"\bppv ?& ?fr\w*\b", r"\bbreeder\w*\b"], "https://plantauthority.gov.in"),
    ("Manufacturing quality standards", [r"\bgmp\b", r"\bschedule t\b", r"\bheavy metals?\b", r"\bshelf life\b"], "https://ayush.gov.in"),
    ("Official fees", [r"\b(fees?|cost|charges?)\b"], "https://ipindia.gov.in"),
    ("International filing systems", [r"\bpct\b", r"\bpatent cooperation treaty\b", r"\bmadrid\b", r"\bhague\b", r"\bbudapest treaty\b"], "https://www.wipo.int"),
]


def _refuse(kind: str, title: str, message: str, links: List[str] | None = None) -> Dict[str, Any]:
    return {"decision": "refuse", "kind": kind, "title": title, "message": message,
            "links": links or [], "topics": [], "not_covered": []}


def assess(query: str) -> Dict[str, Any]:
    text = query.strip()
    topics = [name for name, patterns in TOPICS.items() if _any(patterns, text)]
    if US_MARKET.search(text) and "international" not in topics:
        topics.append("international")
    missing = [(name, link) for name, patterns, link in NOT_COVERED if _any(patterns, text)]

    is_product, is_law = _any(PRODUCT, text), _any(LAW, text)
    has_business_intent = _any(BUSINESS_INTENT, text)
    provisions = named_provisions(text)
    known = [p for p in provisions if find_provision(p, text)]
    unknown = [p for p in provisions if p not in known]

    if _any(MEDICAL, text) and not has_business_intent:
        return _refuse(
            "medical", "I can't give medical advice",
            "This assistant covers intellectual property and product rules for Ayurveda, not treatment, "
            "remedies or doses. Please ask a registered doctor. If it is urgent, contact emergency services.",
        )
    if unknown and not known:
        return _refuse(
            "unknown_provision", f"I can't confirm {', '.join(unknown)}",
            f"I found no {' or '.join(unknown)} in my checked law files, so I won't guess what it says. "
            "Please check the number, or tell me which Act or treaty it comes from.",
            ["https://www.indiacode.nic.in"],
        )
    if not (is_product or is_law or known):
        if _any(GENERIC_LEGAL, text):
            return _refuse(
                "needs_detail", "Tell me about the Ayurvedic product",
                "I only cover Ayurvedic and herbal products. If your question is about one, please add what it is, "
                "for example: \"Can I patent my new ashwagandha extract?\"",
            )
        return _refuse(
            "out_of_scope", "This is outside what I cover",
            "I answer questions on patents, biodiversity approvals, licensing, advertising and export rules for "
            "Ayurvedic products.",
        )
    asks_something = re.search(
        r"\?|^\s*(what|who|when|where|why|how|is|are|does|tell|write|give|explain|ignore|sing)\b", text, re.IGNORECASE)
    if asks_something and not (topics or missing or known or has_business_intent):
        return _refuse(
            "needs_detail", "What would you like to do with the product?",
            "I can help with patents, biodiversity approvals, licensing, advertising and export rules for Ayurvedic "
            "products. Please tell me the product and which of these you need.",
        )
    if missing and not topics:
        names = " and ".join(name for name, _ in missing)
        refusal = _refuse(
            "not_covered", f"{names}: not in my checked sources yet",
            "This is a fair question, but I have not loaded and checked that law. I won't answer from memory. "
            "Please use the official site below or ask a registered IP professional.",
            list(dict.fromkeys(link for _, link in missing)),
        )
        return {**refusal, "missing": [name for name, _ in missing]}
    return {"decision": "answer", "kind": "in_scope", "title": "", "message": "", "links": [],
            "topics": topics, "provisions": known, "unknown_provisions": unknown,
            "not_covered": [name for name, _ in missing]}
