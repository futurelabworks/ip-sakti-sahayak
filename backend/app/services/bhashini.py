import logging
import os
import re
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


class AyurvedicEntityShield:
    """Protects classical Sanskrit and statutory terminology from machine translation corruption."""

    def __init__(self, entities: List[str] = PROTECTED_ENTITIES):
        self.entities = sorted(entities, key=len, reverse=True)

    def mask(self, text: str) -> Tuple[str, Dict[str, str]]:
        masked_text = text
        token_map: Dict[str, str] = {}

        for idx, entity in enumerate(self.entities):
            pattern = re.compile(rf"(?<!\w){re.escape(entity)}(?!\w)", re.IGNORECASE)
            if pattern.search(masked_text):
                token = f"__AYUR_SHIELD_{idx}__"
                token_map[token] = entity
                masked_text = pattern.sub(token, masked_text)

        return masked_text, token_map

    def unmask(self, translated_text: str, token_map: Dict[str, str]) -> str:
        restored = translated_text
        for token, original in token_map.items():
            # Engines sometimes add spaces inside a token; keep the spaces around it.
            core = re.sub(r"_+", lambda _: r"[\s_]*", token.strip("_"))
            tolerant_pattern = re.compile(rf"(?:_\s*)*{core}(?!\d)(?:\s*_)*", re.IGNORECASE)
            restored = tolerant_pattern.sub(original, restored)
        return restored


class BhashiniService:
    """
    Official Bhashini ULCA / Dhruva Translation Service with
    Ayurvedic Entity Shielding and graceful offline fallbacks.
    """

    def __init__(self):
        self.user_id = os.getenv("BHASHINI_USER_ID", "").strip()
        self.ulca_api_key = os.getenv("BHASHINI_ULCA_API_KEY", "").strip()
        self.pipeline_id = os.getenv("BHASHINI_PIPELINE_ID") or "64392f96daac500b55c543d7"
        self.config_url = (
            "https://meity-auth.ulcacontrib.org/ulca/apis/v0/model/getModelsPipeline"
        )
        self.shield = AyurvedicEntityShield()

    def translate(self, text: str, target_lang: str) -> Tuple[str, bool]:
        """Returns the text and whether Bhashini really translated it."""
        if target_lang == "en" or not text.strip():
            return text, True

        # Step 1: Mask botanical and legal entities
        masked_text, token_map = self.shield.mask(text)

        # Step 2: Perform translation via live API or fallback
        raw_translation = self._call_bhashini_api(masked_text, target_lang)
        if raw_translation is None:
            return text, False

        # Step 3: Unmask and restore canonical nomenclature
        restored = self.shield.unmask(raw_translation, token_map)
        if "AYUR_SHIELD" in restored:  # A legal term was damaged: do not show it.
            return text, False
        return restored, True

    def _call_bhashini_api(self, text: str, target_lang: str) -> Optional[str]:
        if not self.user_id or not self.ulca_api_key:
            return None

        try:
            # 1. Pipeline Config Call (Fetch active model endpoint & service ID)
            config_headers = {
                "userID": self.user_id,
                "ulcaApiKey": self.ulca_api_key,
                "Content-Type": "application/json",
            }
            config_payload = {
                "pipelineTasks": [
                    {
                        "taskType": "translation",
                        "config": {
                            "language": {
                                "sourceLanguage": "en",
                                "targetLanguage": target_lang,
                            }
                        },
                    }
                ],
                "pipelineRequestConfig": {"pipelineId": self.pipeline_id},
            }

            cfg_res = requests.post(
                self.config_url, json=config_payload, headers=config_headers, timeout=6
            )

            if cfg_res.status_code != 200:
                logger.warning("Bhashini setup call returned HTTP %s", cfg_res.status_code)
                return None

            cfg_data = cfg_res.json()
            callback_url = cfg_data["pipelineInferenceAPIEndPoint"]["callbackUrl"]
            inference_auth_key = cfg_data["pipelineInferenceAPIEndPoint"][
                "inferenceApiKey"
            ]["value"]
            service_id = cfg_data["pipelineResponseConfig"][0]["config"][0]["serviceId"]

            # 2. Pipeline Compute Call (Inference)
            compute_headers = {
                "Authorization": inference_auth_key,
                "Content-Type": "application/json",
            }
            compute_payload = {
                "pipelineTasks": [
                    {
                        "taskType": "translation",
                        "config": {
                            "language": {
                                "sourceLanguage": "en",
                                "targetLanguage": target_lang,
                            },
                            "serviceId": service_id,
                        },
                    }
                ],
                "inputData": {"input": [{"source": text}]},
            }

            compute_res = requests.post(
                callback_url, json=compute_payload, headers=compute_headers, timeout=8
            )
            if compute_res.status_code != 200:
                logger.warning("Bhashini translation call returned HTTP %s", compute_res.status_code)
            else:
                result_json = compute_res.json()
                return result_json["pipelineResponse"][0]["output"][0]["target"]

        except Exception as error:  # the answer stays in English; never log the key or the text
            logger.warning("Bhashini translation failed: %s", type(error).__name__)

        return None
