"""Specialist agents. Each returns findings, and every finding names its sources.

The wording is prepared and reviewed text chosen by rules. No language model is used
in Phase 1. tests/test_findings.py fails if a finding cites a passage that is missing.
"""

import re
from typing import Any, Dict, List

from app.agents.scope import OTHER_COUNTRY, US_MARKET
from app.rag.corpus import find_provision

PA = "Patents Act 1970"
PR = "Patents Rules 2003 (amended 2024)"
DR = "Drugs Rules 1945"
BD = "Biological Diversity Act 2002"
BR = "Biological Diversity Rules 2024"
AR = "ABS Regulations 2025"
DC = "Drugs & Cosmetics Act 1940 Chapter IV-A"
PH = "CDSCO Phytopharmaceutical Guidelines 2015"
FA = "FSSAI Ayurveda Aahara 2022"
AD = "Drugs and Magic Remedies Act 1954"
WT = "WIPO GRATK Treaty 2024"
US = "US FDA Botanical Guidance 2016"

Finding = Dict[str, Any]


def finding(text: str, *sources: str) -> Finding:
    return {"text": text, "sources": list(sources)}


def ip_agent(category: str, query: str, topics: List[str]) -> List[Finding]:
    c = category.lower()
    out: List[Finding] = []
    if re.search(r"\bpatent\w*\s+(on |for )?(a|the|this|that|my|an unknown|a new)\s+(\w+\s+)?(plant|seed|tree|flower|leaf|root)s?(?=\s*(itself|in whole|in india|or\b|[?.]|$))", query, re.I):
        return [finding(
            "No. A plant, its parts and its seeds cannot be patented in India. Finding a living thing that already exists "
            "in nature is a discovery, not an invention.", f"{PA}, Section 3(j)", f"{PA}, Section 3(c)")]
    if re.search(r"\b(renewal|lapsed?|restore|restoration)\b", query, re.I):
        return [finding(
            "You may be able to get it back. Apply to the Controller in Form 15 within eighteen months from the date on which the patent "
            "stopped. You must show that you did not miss the renewal fee on purpose and that you applied without undue delay.", f"{PA}, Section 60", f"{PA}, Section 61", "Patents Rules 2003, Rule 84")]
    if re.search(r"\b(cancel\w*|revok\w+|revocation)\b", query, re.I):
        return [
            finding("Yes. Within one year from the date on which the grant is published, a person with an interest in the matter can oppose the patent.",
                    f"{PA}, Section 25"),
            finding("The High Court can also cancel a patent. A person with an interest or the Central Government can ask for it. Grounds include: it is not "
                    "new, it is obvious, or the origin of the plants is missing or wrong.", f"{PA}, Section 64")]
    if "classical" in c:
        out.append(finding(
            "A classical recipe taken from an authoritative text has very little chance of getting a product patent in India. "
            "The Patents Act excludes inventions that are in effect traditional knowledge.", f"{PA}, Section 3(p)"))
        out.append(finding(
            "A new process may still qualify if it is new, inventive and industrially applicable. Using a known process "
            "is not enough unless it gives a new product or uses a new reactant.",
            f"{PA}, Section 2(1)(j)", f"{PA}, Section 3(d)"))
    elif "phyto" in c:
        out.append(finding(
            "A purified, standardised fraction can be patentable if it is new, inventive and industrially applicable.",
            f"{PA}, Section 2(1)(j)"))
        out.append(finding(
            "If it is a new form of a known substance, you must show improved efficacy over the known substance.",
            f"{PA}, Section 3(d)"))
        out.append(finding("Knowledge already recorded in traditional use remains excluded.", f"{PA}, Section 3(p)"))
    elif ("uncertain" in c or "clarification" in c) and re.search(r"\bextracts?\b|\bpure form\b", query, re.I):
        out.append(finding(
            "An extract or pure form of a known substance counts as the same substance, unless it works significantly better. "
            "So you may qualify only with evidence that your extract works better.", f"{PA}, Section 3(d)"))
        out.append(finding("Known properties of a traditional ingredient are excluded, so claim what is really new.", f"{PA}, Section 3(p)"))
    elif "uncertain" in c or "clarification" in c:
        return out
    else:
        out.append(finding(
            "A mixture of known herbs is not patentable if it only adds up their known properties. You need evidence that "
            "the combination does more than its parts.", f"{PA}, Section 3(e)"))
        out.append(finding(
            "The recipe is also at risk if it repeats known properties of traditional ingredients.", f"{PA}, Section 3(p)"))
        out.append(finding(
            "A new and inventive product or manufacturing process may qualify.", f"{PA}, Section 2(1)(j)"))
    if re.search(r"\b(therapy|treatment method|dosage regimen|panchakarma)\b", query, re.I):
        out.append(finding("A method of treating people is not patentable in India.", f"{PA}, Section 3(i)"))
    if re.search(r"\b(startup|expedit\w+|faster|quick\w*)\b", query, re.I):
        out.append(finding("Eligible applicants, including startups, can ask for expedited examination.", f"{PR}, Form 18A"))
    return out


FOREIGN = re.compile(
    r"\b(foreign (company|entity|owned|investor|parent|national|citizen|person)|foreign-(owned|controlled)|non-?resident|"
    r"nri|multinational|overseas (company|parent)|non-indian)\b", re.I)


def abs_agent(category: str, query: str, topics: List[str]) -> List[Finding]:
    foreign = bool(FOREIGN.search(query))
    ask = lambda p: re.search(p, query, re.I)  # noqa: E731
    overview = "biodiversity" not in topics
    wants_ipr = overview or "patent" in topics or ask(r"\b(intellectual|ipr?|form)\b")
    wants_rate = ask(r"\b(benefit|share|sharing|rate|turnover|levy|percent|pay|owe)\b|%")
    wants_access = ask(r"\b(sourc\w+|wild|forest|sbb|state biodiversity|commercial\w*|sell\w*|manufactur\w*|cultivat\w+|farm\w*|permission|vaidy?a?|exempt\w*|traded)\b")
    if ask(r"\bresearch (results?|findings|data)\b|\bresults? of (my|our|the) research\b"):
        return [finding(
            "Before you give results of research on an Indian biological resource to a foreign person or a foreign body, "
            "apply to the National Biodiversity Authority for approval. This applies even if you are not paid. "
            "Publishing a research paper is treated separately, under Central Government guidelines.",
            f"{BD}, Section 20", f"{BD}, Section 4")]
    if not (wants_ipr or wants_rate or wants_access):
        wants_ipr = wants_access = True

    out: List[Finding] = []
    if wants_ipr:
        indian = finding(
            "Indian citizen or Indian-controlled company: register with the National Biodiversity Authority (NBA) in "
            "Form 8 before the patent is granted. When you commercialise the patent, seek NBA approval in Form 9.",
            f"{BD}, Section 6", f"{BR}, Form 8", f"{BR}, Form 9")
        overseas = finding(
            "Foreign person or foreign-controlled company: get prior NBA approval in Form 7 before the patent is granted.",
            f"{BD}, Section 6", f"{BD}, Section 3", f"{BR}, Form 7")
        out += [overseas, indian] if foreign else [indian, overseas]
        out.append(finding(
            "This applies when the invention is based on a biological resource accessed from India or on related "
            "traditional knowledge.", f"{BD}, Section 6"))
        if ask(r"\bform (iii|3)\b"):
            out.insert(0, finding(
                "Form III is no longer the correct form. The NBA has replaced it with Form 8 for Indian applicants and "
                "Form 7 for foreign ones.", f"{BR}, Form III"))
    if ask(r"\b(farm\w*|cultivat\w+|grow\w*|grown)\b") and not foreign:
        out.append(finding(
            "Medicinal plants that are cultivated, not taken from the wild, are exempt from prior intimation and benefit "
            "sharing for Indian persons, if there is a certificate of origin. The Biodiversity Management Committee issues "
            "it. Apply on the web portal in Form 11A with a fee of ₹200.",
            f"{AR}, Cultivated medicinal plants", f"{BD}, Section 7"))
    if wants_access or overview:
        out.append(finding(
            "Commercial use by an Indian person needs prior intimation to the State Biodiversity Board. Exemptions cover "
            "codified traditional knowledge, cultivated medicinal plants with a certificate of origin, local growers, and "
            "registered AYUSH practitioners who practise for livelihood.", f"{BD}, Section 7"))
    if ask(r"\b(normally traded|commodit\w+|exempt\w*|section 40)\b"):
        out.append(finding(
            "Section 40 exemptions apply only where the Government has notified them, and they cannot remove the patent "
            "duties in section 6.", f"{BD}, Section 40"))
    if wants_rate:
        out.append(finding(
            "The benefit share is a percentage of yearly sales at the factory price, without government taxes. The percentage depends on turnover. "
            "Up to ₹5 crore, nothing is payable. Above ₹5 crore and up to ₹50 crore, the rate is 0.2%. "
            "Above ₹50 crore and up to ₹250 crore, the rate is 0.4%. Above ₹250 crore, the rate is 0.6%. "
            "High-value resources follow separate terms.",
            f"{AR}, Commercial use"))
        out.append(finding(
            "Above ₹1 crore turnover, an annual statement in Form A is needed even when nothing is payable.",
            f"{AR}, Annual statement"))
        if ask(r"0\.1|0\.5|2014"):
            out.append(finding("The older 0.1% to 0.5% range comes from guidelines that have been replaced.",
                               f"{AR}, 2014 Guidelines"))
    if ask(r"\b(penalt\w+|fine|punish\w*|violat\w+)\b"):
        out.append(finding(
            "Breaking these duties can bring a penalty from ₹1 lakh to ₹50 lakh, or more if the damage is greater.",
            f"{BD}, Section 55"))
    return out


def regulatory_agent(category: str, query: str, topics: List[str]) -> List[Finding]:
    c = category.lower()
    out: List[Finding] = []
    if re.search(r"\baahara?\b", query, re.I) and re.search(r"\b(bab(y|ies)|infants?|toddlers?|child|children|kids?)\b", query, re.I):
        out.append(finding(
            "Ayurveda Aahara cannot be made or sold for infants up to 24 months of age. This is a rule for the product, "
            "not medical advice: ask a doctor before you give any product to a small child.",
            f"{FA}, Critical Formulation Constraints"))
        return out
    if "advertising" in topics:
        out.append(finding(
            "Do not advertise that a medicine cures, treats or prevents a disease on the banned list. The list includes "
            "diabetes, cancer, blood pressure, heart disease and obesity.", f"{AD}, Section 3"))
        out.append(finding(
            "State approval before advertising (Rule 170) has been dropped, but the 1954 Act still applies, so the risk "
            "stays with the advertiser.", f"{DR}, Rule 170"))
        out.append(finding("For a first conviction, the maximum prison term is six months. The court can order a fine instead, or both.", f"{AD}, Penalties"))
        if "aahar" in c:
            out.append(finding("Ayurveda Aahara is food, so it cannot claim to prevent, treat or cure a disease.",
                               f"{FA}, Scope and Legal Boundary"))
    if "licensing" in topics or not topics:
        if "classical" in c:
            out.append(finding(
                "A classical medicine is licensed on its textual reference; trial data is not normally required.",
                f"{DR}, Rule 158B", f"{DC}, Section 3(a)"))
        elif "phyto" in c:
            out.append(finding(
                "This is handled as a new drug by the central regulator (CDSCO), not the State AYUSH authority. It needs at "
                "least four marker compounds and clinical evidence.",
                f"{PH}, Definition (Rule 2(eb))", f"{PH}, Licensing & Approval Gateway (Rule 122DA & 122E)"))
        elif "aahar" in c:
            out.append(finding(
                "This is regulated as food by FSSAI. Vitamins, minerals and amino acids cannot be added.",
                f"{FA}, Scope and Legal Boundary", f"{FA}, Critical Formulation Constraints"))
        elif "proprietary" in c:
            out.append(finding(
                "A patent or proprietary Ayurvedic medicine needs published literature on its ingredients and a pilot study. "
                "A safety study is also needed if it contains a Schedule E(1) ingredient.", f"{DC}, Section 3(h)", f"{DR}, Rule 158B"))
    return out


def international_agent(category: str, query: str, topics: List[str]) -> List[Finding]:
    ask = lambda p: re.search(p, query, re.I)  # noqa: E731
    us = bool(US_MARKET.search(query))
    patent = "patent" in topics or ask(r"\b(disclos\w+|origin|wipo|gratk|treaty)\b")
    benefit = ask(r"\b(nagoya|benefit|consent|genetic)\b") or "biodiversity" in topics
    trips = ask(r"\btrips\b")
    everything = not (us or patent or benefit or trips)
    out: List[Finding] = []
    if patent or everything:
        out.append(finding(
            "The 2024 WIPO treaty on genetic resources is not in force, so its disclosure rule does not bind anyone yet. "
            "It needs 15 parties; the source checked lists 4, and India is not one of them.",
            f"{WT}, Entry into force"))
        out.append(finding(
            "If it comes into force, patent applicants in member countries would have to disclose the origin of genetic "
            "resources and related traditional knowledge.", f"{WT}, Article 3"))
    if ask(r"\b(sanction\w*|revok\w+|penalt\w+)\b"):
        out.append(finding("Under the treaty text, a patent could not be revoked only for non-disclosure unless there was "
                           "fraudulent intent.", f"{WT}, Article 5"))
    if trips or (patent and not ask(r"\b(wipo|gratk)\b")):
        out.append(finding("WTO members must offer patents for new, inventive and industrially applicable inventions, with "
                           "limited exceptions. Each country examines the application under its own law.",
                           "TRIPS Agreement, Article 27"))
    if benefit or everything:
        out.append(finding(
            "Using genetic resources from another country may need that country's prior consent and agreed terms on sharing "
            "benefits. The details come from each country's own law.", "Nagoya Protocol, Prior informed consent and agreed terms"))
    if us or (everything and not ask(OTHER_COUNTRY)):
        out.append(finding(
            "United States: a herbal product may be sold as a dietary supplement, which cannot claim to treat disease, or "
            "developed as a botanical drug, which needs clinical trials.",
            f"{US}, Dual Regulatory Pathways for Ayurvedic Formulations in the US"))
    return out


def named_provision_findings(names: List[str], jurisdiction: str, question: str = "") -> List[Finding]:
    """Shows what our files say about a provision the user named."""
    out = []
    for name in names:
        found = [p for p in find_provision(name, question) if p["jurisdiction"] == jurisdiction]
        for p in found[:4]:
            if p["kind"] == "summary":
                first = p["content"].split("\n")[0].lstrip("- ").strip().strip('"')
                out.append(finding(f"{p['provision']} ({p['title']}): {first}", p["citation_anchor"]))
            else:
                words = p["content"].replace("\n", " ").replace("[", "(").replace("]", ")")
                short = words if len(words) <= 320 else words[:320].rsplit(" ", 1)[0] + " ..."
                out.append(finding(f"{p['citation_anchor']} ({p['title']}) says: \"{short}\" Open the source below to "
                                   "read all of it.", p["citation_anchor"]))
    return out


AGENTS = {
    "ip_agent": ("IN", ip_agent),
    "abs_agent": ("IN", abs_agent),
    "regulatory_agent": ("IN", regulatory_agent),
    "export_agent": ("INT", international_agent),
}
TOPIC_AGENT = {
    "patent": "ip_agent",
    "biodiversity": "abs_agent",
    "advertising": "regulatory_agent",
    "licensing": "regulatory_agent",
    "international": "export_agent",
}
