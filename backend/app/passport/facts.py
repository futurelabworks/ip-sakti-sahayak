"""The facts that decide which rules apply to a product. The website builds its form from this list."""

import re
from typing import Any, Dict, List

UNKNOWN = "unknown"
NOT_SURE = {"value": UNKNOWN, "label": "Not sure"}


def _q(key: str, question: str, options: Dict[str, str], help: str = "", when: Dict[str, List[str]] | None = None) -> Dict[str, Any]:
    return {"key": key, "question": question, "help": help, "when": when or {},
            "options": [{"value": v, "label": label} for v, label in options.items()] + [NOT_SURE]}


QUESTIONS: List[Dict[str, Any]] = [
    _q("use", "How will people use the product?", {
        "medicine": "Medicine, for a disease",
        "food": "Food, for health",
        "cosmetic": "Cosmetic, for skin, hair or body"}),
    _q("recipe", "Where does the recipe come from?", {
        "classical": "Exactly from an old Ayurvedic book",
        "own_known": "My own, all herbs are in the books",
        "own_other": "My own, some herbs are not in them"},
        "The law lists these books in the First Schedule of the Drugs and Cosmetics Act, for example Charaka Samhita. For food, Schedule A of the food regulations has its own list."),
    _q("process", "How are the plants prepared?", {
        "traditional": "Whole, powder, or as in the book",
        "water": "Water extract",
        "hydroalcohol": "Water and alcohol extract",
        "other_solvent": "Extract with another solvent",
        "purified": "Purified, 4 or more measured compounds"},
        "A simple decoction (kwatha) made as in the book belongs to the first choice."),
    _q("same_use", "Is it for the same use as in the old book?", {
        "same": "Yes, the same use", "new": "No, a new use"}, when={"use": ["medicine"]}),
    _q("e1", "Does it contain a poisonous ingredient from Schedule E(1), or a metal or bhasma?", {
        "no": "No", "poison": "Yes, from Schedule E(1)", "metal": "Yes, a metal, bhasma or pishti"},
        "Schedule E(1) is the official list of poisonous Ayurvedic ingredients. This app does not have the list yet, so ask an Ayurvedic expert if you are not sure."),
    _q("applicant", "Who makes or sells the product?", {
        "indian": "Indian person or company",
        "foreign": "Foreigner, NRI or foreign-controlled",
        "practitioner": "Vaidya, hakim or AYUSH practitioner"},
        "An Indian company that a foreigner controls counts as foreign. The third choice is for people who practise for their livelihood."),
    _q("plants", "Where do the plants come from?", {
        "wild": "Collected from the wild in India",
        "farm_certificate": "Grown in India, with certificate",
        "farm": "Grown in India, no certificate",
        "market": "Trader or market in India",
        "abroad": "From another country"},
        "The certificate of origin comes from the local Biodiversity Management Committee."),
    _q("special", "Does it use red sanders, sandalwood, agarwood or a notified threatened species?", {"no": "No", "yes": "Yes"}),
    _q("patent", "Do you want a patent?", {"yes": "Yes", "no": "No"}),
    _q("evidence", "Do you have test results that show it does more than what is already known?", {"yes": "Yes", "no": "No, not yet"},
       "For a mixture: it does more than the herbs do separately. For a new form of a known substance: it works clearly better.",
       {"patent": ["yes", UNKNOWN]}),
]
KEYS = {q["key"]: {o["value"] for o in q["options"]} for q in QUESTIONS}


def clean(facts: Dict[str, Any]) -> Dict[str, str]:
    """Every fact has an allowed value; anything else counts as not sure."""
    return {key: facts.get(key) if facts.get(key) in allowed else UNKNOWN for key, allowed in KEYS.items()}


# Used when the AI model can't be reached. The person checks every fact, so a missed one only costs a click.
WORDS = [
    ("use", "cosmetic", r"\b(cream|lotion|face ?(wash|pack)|hair oil|shampoo|soap|lip balm|cosmetic|skin care|beauty)\b"),
    ("use", "food", r"\b(food|tea|drink|bar|candy|biscuit|laddu|nutrition\w*|aahara?|snack)\b"),
    ("use", "medicine", r"\b(medicine|treat\w*|cure\w*|disease|pain|diabetes|fever|cough|arthritis|disorder)\b"),
    ("recipe", "classical", r"\b(classical|charaka?|sushruta|sharangadhara|samhita|bhavaprakash\w*|sahasrayogam|old (ayurvedic )?book)\b"),
    ("recipe", "own_other", r"\bnot in (any|the|those|these) (\w+ ){0,2}books?\b"),
    ("recipe", "own_known", r"\b(my own|own recipe|new (blend|mix\w*|combination|recipe)|blend\w*)\b"),
    ("process", "purified", r"\b(purified|isolated|fraction|marker compounds?)\b"),
    ("process", "hydroalcohol", r"\b(hydro-?alcohol\w*|ethanol\w*|water and alcohol)\b"),
    ("process", "water", r"\b(water|aqueous) extract\b"),
    ("process", "traditional", r"\b(powder|churna|kwatha?|decoction|whole herb|bhasma)\b"),
    ("e1", "metal", r"\b(bhasma|pishti|mercury|gold ash|lead)\b|भस्म|पिष्टी"),
    ("applicant", "foreign", r"\b(foreign|nri|non-?resident|(german|us|american|uk|japanese) (company|parent|owner))\b"),
    ("applicant", "practitioner", r"\b(i am a|as a) (vaidya?|hakim|ayush (doctor|practitioner))\b"),
    ("applicant", "indian", r"\b(we are|i am) an? indian\b|\bindian (company|startup|citizen)\b"),
    ("plants", "wild", r"\b(wild|forest|jungle)\b"),
    ("plants", "farm", r"\b(farm\w*|cultivat\w+|grown?)\b"),
    ("plants", "abroad", r"\b(imported|from (nepal|china|sri lanka|indonesia))\b"),
    ("plants", "market", r"\b(trader|mandi|market)\b"),
    ("special", "yes", r"\b(red sanders|sandalwood|agarwood|chandan)\b|चंदन|अगर ?काष्ठ|रक्त ?चंदन"),
    ("patent", "no", r"\b(no|not|without|don't) (\w+ ){0,3}patent"),
    ("patent", "yes", r"\bpatent\w*\b"),
]


# A wrong "no" here would hide a duty, so the AI may not decide these without the words in the description.
NEEDS_WORDS = {
    ("e1", "no"): r"\bno (poison\w*|toxic|metals?|bhasma)|schedule e",
    ("special", "no"): r"\bno (sandalwood|red sanders|agarwood)",
    ("plants", "farm_certificate"): r"certificate|प्रमाण ?पत्र",
    ("evidence", "yes"): r"\b(tests?|tested|trial|study|studies|data|results?|evidence|proof)\b|परीक्षण|अध्ययन",
    ("same_use", "same"): r"\b(same|traditional|textual) (use|indication)|as in the (old )?book|उपयोग",
    ("same_use", "new"): r"\bnew (use|indication)|नया उपयोग",
}


def careful(facts: Dict[str, str], text: str) -> Dict[str, str]:
    """Keeps only what the description supports, and adds the special plants and metals that it names."""
    kept = {k: UNKNOWN if (k, v) in NEEDS_WORDS and not re.search(NEEDS_WORDS[k, v], text, re.IGNORECASE) else v for k, v in facts.items()}
    named = from_words(text)
    return {**kept, **{k: named[k] for k in ("special", "e1") if named[k] != UNKNOWN}}


def from_words(text: str) -> Dict[str, str]:
    facts: Dict[str, str] = {}
    for key, value, pattern in WORDS:
        if key not in facts and re.search(pattern, text, re.IGNORECASE):
            facts[key] = value
    return clean(facts)
