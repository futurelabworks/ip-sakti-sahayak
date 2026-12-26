import re
from typing import List, Tuple


class DPDPGuard:
    """
    Enforces compliance with the Digital Personal Data Protection (DPDP) Act, 2023.
    Redacts personal identifiers, commercial manufacturing premises, and trade-secret ratios.
    """

    def __init__(self):
        self.email_regex = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+")
        self.phone_regex = re.compile(r"(?:\+91[\-\s]?|91[\-\s]?|0)?[6-9]\d{9}\b")
        self.aadhaar_regex = re.compile(r"\b\d{4}\s\d{4}\s\d{4}\b")
        self.pan_regex = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]{1}\b")
        self.ratio_regex = re.compile(
            r"\b\d+(\.\d+)?\s*(%|percent|ratio|w/w|v/v)\b", re.IGNORECASE
        )
        # Masks commercial manufacturing facilities and 6-digit postal PIN codes
        self.location_regex = re.compile(
            r"\b(Plot\s*No\.?\s*\d+|Industrial\s*Area|MIDC|GIDC|RIICO|Phase\s*-[I|V|X\d]+|\b\d{6}\b)",
            re.IGNORECASE,
        )

    def sanitize(self, text: str) -> Tuple[str, List[str]]:
        redacted_log = []
        clean_text = text

        if self.email_regex.search(clean_text):
            clean_text = self.email_regex.sub("[REDACTED_EMAIL_DPDP]", clean_text)
            redacted_log.append("Email Address")

        if self.phone_regex.search(clean_text):
            clean_text = self.phone_regex.sub("[REDACTED_PHONE_DPDP]", clean_text)
            redacted_log.append("Indian Phone Number")

        if self.aadhaar_regex.search(clean_text):
            clean_text = self.aadhaar_regex.sub("[REDACTED_AADHAAR_DPDP]", clean_text)
            redacted_log.append("Aadhaar Identifier")

        if self.pan_regex.search(clean_text):
            clean_text = self.pan_regex.sub("[REDACTED_PAN_DPDP]", clean_text)
            redacted_log.append("PAN Card Number")

        if self.ratio_regex.search(clean_text):
            clean_text = self.ratio_regex.sub(
                "[REDACTED_PROPRIETARY_RATIO]", clean_text
            )
            redacted_log.append("Proprietary Formulation Ratio")

        if self.location_regex.search(clean_text):
            clean_text = self.location_regex.sub(
                "[REDACTED_MANUFACTURING_PREMISES]", clean_text
            )
            redacted_log.append("Commercial Premises / PIN")

        return clean_text, redacted_log
