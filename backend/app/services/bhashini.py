import logging
import os
import re
import unicodedata
import requests
from pathlib import Path
from typing import Dict, List, Tuple, Optional
from dotenv import load_dotenv

# Load credentials from backend/.env
BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env")

logger = logging.getLogger("ip_sakti")

# Canonical Ayurvedic, botanical, and statutory tokens protected from translation corruption
PROTECTED_ENTITIES = [
    # Botanical Taxa & Common Names
    "Withania somnifera",
    "Ashwagandha",
    "Curcuma longa",
    "Curcumin",
    "Ocimum sanctum",
    "Tulsi",
    "Piper longum",
    "Pippali",
    "Triphala",
    "Phyllanthus emblica",
    "Amla",
    "Tinospora cordifolia",
    "Giloy",
    "Guduchi",
    "Bacopa monnieri",
    "Brahmi",
    "Commiphora mukul",
    "Guggulu",
    "Azadirachta indica",
    "Neem",
    "Terminalia arjuna",
    "Arjuna",
    # Classical Dosages & Galenical Forms
    "Kwatha",
    "Asava",
    "Arishta",
    "Bhasma",
    "Taila",
    "Ghrita",
    "Lehyam",
    "Vati",
    "Gutika",
    "Churna",
    "Rasayana",
    "Avaleha",
    # Authoritative Texts
    "Charaka Samhita",
    "Sushruta Samhita",
    "Ashtanga Hridaya",
    "Sahasrayogam",
    "Bhavaprakasha",
    "Sharangadhara Samhita",
    "First Schedule",
    # Statutory Provisions & Regulatory Bodies
    "Section 3(p)",
    "Section 3(e)",
    "Section 3(d)",
    "Section 3(i)",
    "Section 2(1)(j)",
    "Rule 158B",
    "Rule 122E",
    "Rule 122DA",
    "Rule 131",
    "Form 27",
    "Form 18A",
    "Form 1",
    "Form I",
    "Form II",
    "Form III",
    "Form 7",
    "Form 8",
    "Form 9",
    "Form 11A",
    "Form 11",
    "Form A",
    "Form B",
    "Form 2",
    "Form 10",
    "Form 12",
    "Form 15",
    "Form 24D",
    "Form 24E",
    "Form 25D",
    "Loan Licence",
    "Schedule E(1)",
    "Schedule T",
    "e-AUSHADHI",
    "Rule 170",
    "Section 2(1)(j)",
    "Form IV",
    "NBA",
    "SBB",
    "BMC",
    "TKDL",
    "WIPO GRATK Treaty",
    "Nagoya Protocol",
    "TRIPS Article 27",
    "Ayurveda Aahara",
    "FSSAI",
    "CDSCO",
]

SUPPORTED_LANGUAGES = {
    "en": "English",
    "hi": "Hindi (हिन्दी)",
    "ta": "Tamil (தமிழ்)",
    "te": "Telugu (తెలుగు)",
    "kn": "Kannada (ಕನ್ನಡ)",
    "ml": "Malayalam (മലയാളം)",
    "mr": "Marathi (मराठी)",
    "bn": "Bengali (বাংলা)",
    "gu": "Gujarati (ગુજરાતી)",
}


# Each works for most sentences. If a name or number is lost, the sentence is tried again with the next one.
MARKERS = ("<{}>", "#{}", "www.t{}.in")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")
PERCENTAGE = re.compile(r"\d+(?:\.\d+)?\s?%")


def numbers(text: str) -> set:
    """All numbers in a text. Digits of Indian scripts count as the same numbers."""
    plain = "".join(str(unicodedata.digit(c)) if c.isdigit() else c for c in text)
    return set(re.findall(r"\d+(?:\.\d+)?", plain))


class AyurvedicEntityShield:
    """Swaps legal names, herb names and percentages for markers, which Bhashini usually leaves unchanged."""

    def __init__(self, entities: List[str] = PROTECTED_ENTITIES):
        self.entities = sorted(entities, key=len, reverse=True)
        self.patterns = [re.compile(rf"(?<!\w){re.escape(e)}(?!\w)", re.IGNORECASE) for e in self.entities]

    def mask(self, text: str, marker: str = MARKERS[0]) -> Tuple[str, Dict[str, str]]:
        names: Dict[str, str] = {}
        for entity, pattern in zip(self.entities, self.patterns):
            if pattern.search(text):
                token = marker.format(len(names) + 1)
                names[token] = entity
                text = pattern.sub(token, text)

        def percentage(match: re.Match) -> str:
            token = marker.format(len(names) + 1)
            names[token] = match.group()
            return token

        return PERCENTAGE.sub(percentage, text), names

    def unmask(self, text: str, names: Dict[str, str]) -> str:
        for token, name in sorted(names.items(), key=lambda item: -len(item[0])):  # #12 before #1
            text = re.sub(r"\s*".join(map(re.escape, token)), lambda _: name, text)
        return text

    def is_complete(self, original: str, restored: str, names: Dict[str, str]) -> bool:
        """True if no protected name and no number was lost or left as a marker."""
        return (not re.search(r"[<>#]|www", restored)
                and all(restored.count(name) >= original.count(name) for name in names.values())
                and numbers(original) <= numbers(restored))


class BhashiniService:
    """Translates answers with Bhashini, India's public language service.

    Uses the current method: one call with the Inference key.
    https://bhashini-developer-portal.bhashini.co.in/docs/get-started/quick-start
    """

    URL = "https://dhruva-api.bhashini.gov.in/services/inference/pipeline"
    MODEL = "ai4bharat/indictrans-v2-all-gpu--t4"

    def __init__(self):
        self.key = os.getenv("BHASHINI_INFERENCE_KEY", "").strip()
        self.shield = AyurvedicEntityShield()

    @property
    def configured(self) -> bool:
        return bool(self.key)

    def translate(self, text: str, target_lang: str) -> Tuple[str, bool]:
        """Returns the text and whether all of it was really translated."""
        if target_lang == "en" or not text.strip():
            return text, True
        if not self.configured:
            return text, False

        # Bullets and [sources] stay as they are. The text between them is translated sentence by sentence.
        lines = [re.match(r"^(\s*(?:•\s*)?)(.*?)(\s*\[[^\]]*\])?\s*$", line).groups("") for line in text.split("\n")]
        sentences = list(dict.fromkeys(s for _, body, _ in lines for s in SENTENCE_END.split(body) if s))
        done: Dict[str, str] = {}
        for marker in MARKERS:
            waiting = [s for s in sentences if s not in done]
            if not waiting:
                break
            masked = [self.shield.mask(s, marker) for s in waiting]
            results = self._call([sent for sent, _ in masked], target_lang)
            if results is None:
                return text, False
            for sentence, (sent, names), result in zip(waiting, masked, results):
                restored = self.shield.unmask(result, names)
                if self.shield.is_complete(self.shield.unmask(sent, names), restored, names):
                    done[sentence] = restored
        if len(done) < len(sentences):
            logger.warning("Bhashini lost a legal name or a number, so the answer stays in English")
            return text, False
        return "\n".join(start + " ".join(done[s] for s in SENTENCE_END.split(body) if s) + sources
                         for start, body, sources in lines), True

    def _call(self, sentences: List[str], target_lang: str) -> Optional[List[str]]:
        try:
            response = requests.post(
                self.URL, headers={"Accept": "*/*", "Authorization": self.key}, timeout=20,
                json={
                    "pipelineTasks": [{"taskType": "translation", "config": {
                        "language": {"sourceLanguage": "en", "targetLanguage": target_lang}, "serviceId": self.MODEL}}],
                    "inputData": {"input": [{"source": s} for s in sentences]},
                })
            if response.status_code != 200:
                logger.warning("Bhashini returned HTTP %s", response.status_code)
                return None
            targets = [item["target"] for item in response.json()["pipelineResponse"][0]["output"]]
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError) as error:
            logger.warning("Bhashini failed: %s", type(error).__name__)  # never log the key or the text
            return None
        if len(targets) != len(sentences) or not all(targets):
            logger.warning("Bhashini returned an incomplete answer")
            return None
        return targets
