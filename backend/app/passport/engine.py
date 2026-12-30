"""The Product Passport: fixed rules that turn product facts into one page of duties, each with its source.

No language model decides anything here. Every sentence is prepared text, and every point names the law it comes from.
Points have a fixed id, so the website can show what changed when one fact changes.
"""

from typing import Any, Dict, List, Optional

from app.passport.facts import QUESTIONS, UNKNOWN, clean
from app.rag.corpus import get_official, get_passage, with_official_text

PA, PR = "Patents Act 1970", "Patents Rules 2003 (amended 2024)"
DR, DC, DC4 = "Drugs Rules 1945", "Drugs & Cosmetics Act 1940", "Drugs & Cosmetics Act 1940 Chapter IV-A"
BD, BR, AR = "Biological Diversity Act 2002", "Biological Diversity Rules 2024", "ABS Regulations 2025"
PH, FA, AD = "CDSCO Phytopharmaceutical Guidelines 2015", "FSSAI Ayurveda Aahara 2022", "Drugs and Magic Remedies Act 1954"

TYPES = {
    "classical": "Classical Ayurvedic medicine",
    "proprietary": "Patent or proprietary Ayurvedic medicine",
    "phyto": "Phytopharmaceutical drug",
    "new_drug": "New or non-classical drug",
    "food": "Ayurveda Aahara (food)",
    "cosmetic": "Ayurvedic cosmetic",
}
ASU = {"classical", "proprietary"}  # licensed by the State under the Ayurvedic part of the drug law
EXTRACTS = {"water", "hydroalcohol", "other_solvent"}


def _p(id: str, text: str, *sources: str) -> Dict[str, Any]:
    return {"id": id, "text": text, "sources": list(sources)}


def _open(id: str, text: str) -> Dict[str, Any]:
    """Something this app can't answer from its law files. It has no source, and the page shows it differently."""
    return {"id": id, "text": text, "sources": [], "open": True}


def product_type(f: Dict[str, str]) -> Dict[str, Any]:
    """Returns {'type', 'why': [points]}. The type is None when a deciding fact is missing."""
    use, recipe, process, e1 = f["use"], f["recipe"], f["process"], f["e1"]
    if use == "food":
        if e1 in {"poison", "metal"}:
            return {"type": None, "why": [_p("type.food_excluded",
                "This cannot be sold as Ayurveda Aahara. Food with a Schedule E(1) herb, a metal-based Ayurvedic medicine, a bhasma or a pishti is "
                "excluded. Remove that ingredient, or treat the product as a medicine.", f"{FA}, Regulation 2")]}
        why = [_p("type.food", "It is a food made with the recipes, ingredients or processes of the listed books of Ayurveda, and not a medicine.",
                  f"{FA}, Regulation 2")]
        if recipe == "own_other":
            why.append(_p("type.food_other", "Other botanical ingredients are allowed only if they fit the concept of Ayurveda Aahara.", f"{FA}, Regulation 2"))
        return {"type": "food", "why": why}
    if use == "cosmetic":
        return {"type": "cosmetic", "why": [_p("type.cosmetic",
            "It is applied to the body for cleansing, beautifying or changing the appearance. If you claim that it treats a disease, it becomes a medicine.",
            f"{DC}, Section 3")]}
    if use == UNKNOWN:
        return {"type": None, "why": []}
    if process == "purified":
        return {"type": "phyto", "why": [_p("type.phyto",
            "It is a purified and standardised fraction of a plant extract with at least four measured compounds, used for a disease.",
            f"{DR}, Rule 2 (phytopharmaceutical drug)")]}
    if recipe == "own_other":
        return {"type": "new_drug", "why": [_p("type.new_drug",
            "Some ingredients are not in the authoritative books. So it is neither a classical nor a proprietary Ayurvedic medicine, although it is still a drug.",
            f"{DC}, Section 3")]}
    if recipe == "classical" and process in EXTRACTS:
        return {"type": "proprietary", "why": [_p("type.extract",
            "The recipe is classical, but an extract is not the preparation in the old book. The rules list plant extracts under patent or proprietary "
            "medicine. If the book itself describes this extract, ask the State licensing authority to treat it as classical.",
            f"{DC}, Section 3", f"{DR}, Rule 158B")]}
    if recipe == "classical":
        return {"type": "classical", "why": [_p("type.classical",
            "It is made only according to a formula in an authoritative book listed in the First Schedule.", f"{DC}, Section 3")]}
    if recipe == "own_known":
        return {"type": "proprietary", "why": [_p("type.proprietary",
            "All ingredients are in the authoritative books, but the recipe itself is not. It must not be given by injection.", f"{DC}, Section 3")]}
    return {"type": None, "why": []}


def patent(f: Dict[str, str]) -> Dict[str, Any]:
    points: List[Dict[str, Any]] = []
    if f["patent"] == "no":
        return {"verdict": "Not needed", "level": "none", "points": [_p("patent.none",
            "You chose not to apply. A patent would give you the right to stop others from making, using or selling the invention.", f"{PA}, Section 48")]}
    if f["recipe"] == "classical" and f["process"] in {"traditional", UNKNOWN}:
        verdict, level = "Very unlikely", "stop"
        points += [
            _p("patent.classical", "A recipe from an old Ayurvedic book is, in effect, traditional knowledge. The law does not treat it as an invention.",
               f"{PA}, Section 3(p)"),
            _p("patent.process", "A new way of making it may still qualify, if it is new, inventive and useful in industry. A known process is not enough, "
               "unless it gives a new product or uses a new reactant.", f"{PA}, Section 2(1)(j)", f"{PA}, Section 3(d)")]
    elif f["process"] in EXTRACTS | {"purified"}:
        has = f["evidence"] == "yes"
        verdict, level = ("Possible", "go") if has else ("Only with proof", "care")
        points += [
            _p("patent.form", "An extract or pure form of a known substance counts as the same substance, unless it works significantly better.",
               f"{PA}, Section 3(d)"),
            _p("patent.known", "Known properties of a traditional ingredient are excluded, so claim what is really new.", f"{PA}, Section 3(p)")]
    elif f["recipe"] in {"own_known", "own_other"}:
        has = f["evidence"] == "yes"
        verdict, level = ("Possible", "go") if has else ("Only with proof", "care")
        points += [
            _p("patent.mixture", "A mixture is not an invention if it only adds up the known properties of its herbs. You need evidence that the mixture does more.",
               f"{PA}, Section 3(e)"),
            _p("patent.known", "Known properties of a traditional ingredient are excluded, so claim what is really new.", f"{PA}, Section 3(p)")]
    else:
        verdict, level = "Depends", "care"
        points.append(_p("patent.basic", "An invention must be new, inventive and useful in industry.", f"{PA}, Section 2(1)(j)"))
    points += [
        _p("patent.secret", "Do not publish or openly sell it before you file. Earlier publication, or public use in India, is a ground to oppose the patent.",
           f"{PA}, Section 25"),
        _p("patent.origin", "Name the source and geographical origin of the plants in the application. Leaving it out, or naming it wrongly, is a ground to "
           "oppose or cancel the patent.", f"{PA}, Section 25", f"{PA}, Section 64"),
        _p("patent.fast", "A startup, a small entity or a woman applicant can ask for faster examination in Form 18A.", f"{PR}, Form 18A")]
    return {"verdict": verdict, "level": level, "points": points}


def biodiversity(f: Dict[str, str]) -> Dict[str, Any]:
    who, plants, wants = f["applicant"], f["plants"], f["patent"] != "no"
    points: List[Dict[str, Any]] = []
    if plants == "abroad":
        points += [
            _p("bio.abroad", "For plants obtained from a foreign country, submit a declaration in Form 10 on the National Biodiversity Authority (NBA) web portal.",
               f"{BR}, Rule 18"),
            _open("bio.abroad_law", "That country's own law may need its permission. This app does not have the laws of other countries.")]
        return {"verdict": "Declaration needed", "level": "care", "points": points}

    exempt = False
    if who == "foreign":
        verdict, level = "NBA approval first", "stop"
        points.append(_p("bio.foreign_access", "Get NBA approval before you obtain the plants. Use Form 1 for research and Form 2 for commercial use.",
                         f"{BD}, Section 3", f"{BR}, Rule 13"))
        if wants:
            points.append(_p("bio.form7", "For a patent, get NBA approval in Form 7 before the patent is granted.", f"{BD}, Section 6", f"{BR}, Form 7"))
    else:
        intimation = _p("bio.intimation", "Before commercial use, inform the State Biodiversity Board in Form B on the web portal. The fee is ₹2,000 for an individual "
                        "and ₹5,000 for an entity. If the Board does not reply within 15 days, it counts as approved for one year.",
                        f"{BD}, Section 7", f"{AR}, Regulation 5")
        verdict, level = "Inform the State Board", "care"
        if who == "practitioner":
            exempt = True
            verdict, level = "Exempt for your practice", "go"
            points.append(_p("bio.practitioner", "Vaidyas, hakims and registered AYUSH practitioners who practise for their livelihood do not have to inform the State "
                             "Biodiversity Board.", f"{BD}, Section 7"))
        elif plants == "farm_certificate":
            exempt = True
            verdict, level = "Exempt with the certificate", "go"
            points.append(_p("bio.certificate", "Cultivated medicinal plants with a certificate of origin are exempt from informing the State Biodiversity Board. "
                             "Keep the certificate (Form 12) for every supplier.", f"{BD}, Section 7", f"{AR}, Cultivated medicinal plants"))
        elif plants == "farm":
            points += [_p("bio.get_certificate", "Get a certificate of origin first. Apply to the Biodiversity Management Committee in Form 11A; the fee is ₹200. "
                          "With it, cultivated medicinal plants are exempt. Without it, the next point applies.",
                          f"{BD}, Section 7", f"{AR}, Cultivated medicinal plants"), intimation]
        else:
            points.append(intimation)
            if plants in {"market", UNKNOWN}:
                points.append(_p("bio.ask_supplier", "Ask your supplier whether the plants were cultivated and have a certificate of origin. If yes, you may be exempt.",
                                 f"{BD}, Section 7"))
        if f["recipe"] == "classical" and not exempt:
            points.append(_p("bio.codified", "The law also exempts knowledge from the authoritative books. Ask the State Biodiversity Board whether this covers the plants "
                             "you buy. Do not assume it.", f"{BD}, Section 7", f"{BD}, Section 2"))
        if wants:
            points += [
                _p("bio.form8", "For a patent, register with the NBA in Form 8 before the patent is granted.", f"{BD}, Section 6", f"{BR}, Form 8"),
                _p("bio.form9", "Before you sell under the patent, get NBA approval in Form 9.", f"{BD}, Section 6", f"{BR}, Form 9")]
            if exempt:
                verdict, level = "Exempt, except for a patent", "care"
    if f["special"] == "yes":
        level = "stop"
        points.append(_p("bio.special", "Red sanders, sandalwood, agarwood and notified threatened species have a higher share: at least 5% of the sale, auction or "
                         "purchase amount, paid in advance. The authority decides each case.", f"{AR}, Regulation 5" if who != "foreign" else f"{AR}, Regulation 4"))
    points.append(_p("bio.penalty", "Breaking these duties can bring a penalty from ₹1 lakh to ₹50 lakh, or more if the damage is greater.", f"{BD}, Section 55"))
    return {"verdict": verdict, "level": level, "points": points, "exempt": exempt}


def _rupees(amount: float) -> str:
    whole = str(int(round(amount)))
    head, tail = whole[:-3], whole[-3:]
    while head:
        tail, head = f"{head[-2:]},{tail}", head[:-2]
    return f"₹{tail}"


def benefit_share(f: Dict[str, str], bio: Dict[str, Any], turnover: Optional[float], sales: Optional[float]) -> Dict[str, Any]:
    """Turnover and product sales are in crore rupees. Sales are at the factory price, without government taxes."""
    foreign = f["applicant"] == "foreign"
    rule = f"{AR}, Regulation 4" if foreign else f"{AR}, Regulation 5"
    points = []
    if f["plants"] == "abroad":
        return {"verdict": "Not from India", "level": "none", "points": [_p("share.abroad",
            "The Indian benefit share is for biological resources from India.", f"{BD}, Section 2")]}
    if bio.get("exempt"):
        verdict, level = "Nothing for normal sales", "go"
        points.append(_p("share.exempt", "Because you are exempt from section 7, no benefit share is due for normal commercial use.", f"{BD}, Section 7"))
    elif turnover is None:
        verdict, level = "Enter your turnover", "care"
        points.append(_p("share.slabs", "Up to ₹5 crore yearly turnover, nothing is payable. Above ₹5 crore and up to ₹50 crore, the rate is 0.2%. Above ₹50 crore and up to "
                         "₹250 crore, the rate is 0.4%. Above ₹250 crore, the rate is 0.6%. The rate is on yearly sales of the product at the factory price, without "
                         "government taxes.", rule))
    else:
        rate = 0 if turnover <= 5 else 0.2 if turnover <= 50 else 0.4 if turnover <= 250 else 0.6
        if not rate:
            verdict, level = "Nothing to pay", "go"
            points.append(_p("share.nil", "Your yearly turnover is not above ₹5 crore, so no benefit share is payable.", rule))
        else:
            verdict, level = f"{rate}% of sales", "care"
            text = f"Your turnover of ₹{turnover:g} crore gives a rate of {rate}% on yearly sales of the product at the factory price, without government taxes."
            if sales is not None:
                due = sales * 1e7 * rate / 100
                verdict = f"About {_rupees(due)} a year"
                text += f" On sales of ₹{sales:g} crore this is {_rupees(sales * 1e7)} × {rate}% = {_rupees(due)} a year."
            points.append(_p("share.rate", text, rule))
        if turnover > 1:
            points.append(_p("share.form_a", "File a yearly statement in Form A, even when nothing is payable. It is due within three months after your income tax return "
                             "is final.", rule))
    if f["special"] == "yes":
        verdict, level = "Higher: the authority decides", "stop"
        points.append(_p("share.special", "For red sanders, sandalwood, agarwood and threatened species, the share is also 20% higher than the normal amount.", rule))
    if f["patent"] != "no":
        points.append(_p("share.patent", "If you sell under a granted patent, a different share applies instead: up to 1% of yearly sales at the factory price, decided case by "
                         "case. It is 25% higher if traditional knowledge is part of the invention.", f"{AR}, Regulation 8" if foreign else f"{AR}, Regulation 9"))
    return {"verdict": verdict, "level": level, "points": points}


def licence(f: Dict[str, str], kind: Optional[str]) -> Dict[str, Any]:
    points: List[Dict[str, Any]] = []
    if kind in ASU:
        fee = "₹2,000" if kind == "classical" else "₹3,000 for the first ten products"
        points += [
            _p("licence.form", f"Apply to the State licensing authority in Form 24D on the e-AUSHADHI portal. The fee is {fee}. The licence comes in Form 25D.",
               f"{DR}, Rule 153", f"{DR}, Rule 154"),
            _p("licence.factory", "The factory must meet the hygiene rules of Schedule T. You get the Good Manufacturing Practices certificate together with the licence.",
               f"{DR}, Rule 157"),
            _p("licence.loan", "If a licensed factory makes it for you, apply for a loan licence in Form 24E instead.", f"{DR}, Rule 153A", f"{DR}, Rule 154A")]
        if f["applicant"] == "practitioner":
            points.insert(0, _p("licence.own_patients", "Vaidyas and Hakims who make a medicine only for their own patients do not need this licence. You need it to sell to others.",
                                f"{DC}, Section 33EE"))
        points += _evidence(f, kind)
        points.append(_p("licence.yearly", "The licence has no end date, but you must submit a self-declaration every year. Without it, the licence is suspended.", f"{DR}, Rule 156"))
        return {"verdict": "State AYUSH licence", "level": "care", "points": points}
    if kind == "phyto":
        return {"verdict": "New drug approval (CDSCO)", "level": "stop", "points": [
            _p("licence.phyto", "The central drug regulator (CDSCO) handles this, not the State AYUSH authority. It follows the new drug route, which needs clinical trials.",
               f"{PH}, Licensing & Approval Gateway (Rule 122DA & 122E)"),
            _open("licence.new_rules", "The New Drugs and Clinical Trials Rules, 2019 are not in this app yet. Confirm the present steps with CDSCO.")]}
    if kind == "new_drug":
        return {"verdict": "Ask CDSCO", "level": "stop", "points": [
            _p("licence.not_asu", "The Ayurvedic licence covers only classical and proprietary medicines whose ingredients are all in the authoritative books.",
               f"{DC}, Section 3", f"{DR}, Rule 153"),
            _open("licence.new_drug", "The rules for new drugs (New Drugs and Clinical Trials Rules, 2019) are not in this app yet. Ask CDSCO which approval you need. "
                  "Replacing the ingredient that is not in the books may avoid this.")]}
    if kind == "food":
        return {"verdict": "Food licence (FSSAI)", "level": "care", "points": [
            _p("licence.food_factory", "Make it under the hygiene rules in Schedule 4 of the FSSAI licensing regulations.", f"{FA}, Regulation 3"),
            _p("licence.food_ingredients", "Do not add vitamins, minerals or amino acids. Use only the additives listed in Schedule C.",
               f"{FA}, Regulation 3", f"{FA}, Regulation 4"),
            _p("licence.food_babies", "It cannot be made or sold for infants up to 24 months of age.", f"{FA}, Regulation 3"),
            _p("licence.food_prior", "Some categories in Schedule B need FSSAI approval before sale.", f"{FA}, Regulation 10"),
            _open("licence.food_form", "The FSSAI licensing regulations of 2011 are not in this app, so check the licence form and fee on the FSSAI site.")]}
    if kind == "cosmetic":
        points = []
        if f["recipe"] in {"classical", "own_known"}:
            points += [
                _p("licence.beauty", "The Ayurvedic rules cover beauty products for oral, skin, hair and body care whose ingredients are all in the authoritative books.", f"{DR}, Rule 158B"),
                _p("licence.beauty_proof", "For the use in the old book, give a copy of the book reference for each ingredient. Safety and effectiveness studies are not needed, "
                   "unless it contains a Schedule E(1) ingredient.", f"{DR}, Rule 158B")]
            verdict = "State AYUSH licence, or cosmetics rules"
        else:
            verdict = "Cosmetics rules"
        points.append(_open("licence.cosmetics", "The Cosmetics Rules, 2020 are not in this app yet. Ask the State licensing authority which licence fits your product."))
        return {"verdict": verdict, "level": "care", "points": points}
    return {"verdict": "Depends on the type", "level": "care", "points": []}


def _evidence(f: Dict[str, str], kind: str) -> List[Dict[str, Any]]:
    """What Rule 158B asks for, from its three tables."""
    rule = f"{DR}, Rule 158B"
    if f["e1"] == "poison":
        return [_p("proof.e1", "Because of the Schedule E(1) ingredient, you need a safety study, published literature and proof of effectiveness.", rule)]
    new, process = f["same_use"] == "new", f["process"]
    out = []
    if process == "water":
        out.append(_p("proof.water", "For a water extract, " + ("proof of effectiveness is needed, because the use is new." if new
                      else "no safety study or proof of effectiveness is needed for the use in the old book."), rule))
    elif process == "hydroalcohol":
        out.append(_p("proof.hydro", "For a water and alcohol extract, " + ("a safety study and proof of effectiveness are needed, because the use is new." if new
                      else "no safety study or proof of effectiveness is needed for the use in the old book. Published literature may be asked for."), rule))
    elif process == "other_solvent":
        out.append(_p("proof.solvent", "For an extract made with another solvent, you need proof of effectiveness and safety studies: acute, chronic, mutagenicity and "
                      "teratogenicity.", rule))
    elif kind == "classical":
        out.append(_p("proof.classical", "For a new use, you need proof of effectiveness." if new
                      else "Give published literature, meaning the old book. A safety study and proof of effectiveness are not needed.", rule))
    else:
        out.append(_p("proof.proprietary", "Give published literature on the ingredients and a pilot study. A safety study is not needed.", rule))
    if f["e1"] == UNKNOWN:
        out.append(_p("proof.e1_unknown", "If any ingredient is on the Schedule E(1) poison list, you also need a safety study.", rule))
    return out


def claims(f: Dict[str, str], kind: Optional[str]) -> Dict[str, Any]:
    if kind == "food":
        return {"verdict": "No disease claims", "level": "stop", "points": [
            _p("claims.food", "The label and ads must not say that the food prevents, treats or cures a disease.", f"{FA}, Regulation 8"),
            _p("claims.food_health", "Health claims must follow Schedule B, and some need approval.", f"{FA}, Regulation 9"),
            _p("label.food", "The front of the pack must show “AYURVEDA AAHARA” and the official logo. The label must also say “ONLY FOR DIETARY USE”, who it is for and how long to use it, "
               "and carry the warnings listed in the rule.", f"{FA}, Regulation 13")]}
    points = [
        _p("claims.banned", "Do not advertise that it cures, treats or prevents a disease on the banned list. The list includes diabetes, cancer, blood pressure, heart disease and obesity.",
           f"{AD}, Section 3"),
        _p("claims.jail", "A first conviction can bring up to six months in prison, a fine, or both.", f"{AD}, Penalties"),
        _p("claims.rule170", "State approval before advertising (Rule 170) has been dropped, but the 1954 Act still applies.", f"{DR}, Rule 170")]
    if kind in ASU:
        points.append(_p("label.asu", "The label needs the words “Ayurvedic medicine”, the full ingredient list with botanical names and quantities, the licence number, the batch number and "
                         "the date of manufacture. Rule 161 has the full list.", f"{DR}, Rule 161"))
        points.append(_p("label.expiry", "The label must also show the expiry date.", f"{DR}, Rule 161B"))
        points.append(_p("label.name", "Use the name from the old book, without adding a prefix or suffix." if kind == "classical"
                         else "Do not name it after a classical medicine. A product made from a single plant is an exception.", f"{DR}, Rule 157"))
        if f["e1"] == "poison":
            points.append(_p("label.caution", "If it is taken internally, the label must say “Caution: to be taken under medical supervision” in English and Hindi.", f"{DR}, Rule 161"))
    return {"verdict": "No banned disease claims", "level": "stop", "points": points}


FORMS = {  # point id -> (form, what it is for, where)
    "bio.foreign_access": ("Form 1 or Form 2", "Approval to use Indian plants", "NBA web portal"),
    "bio.form7": ("Form 7", "Approval before the patent is granted", "NBA web portal"),
    "bio.form8": ("Form 8", "Registration before the patent is granted", "NBA web portal"),
    "bio.form9": ("Form 9", "Approval before you sell under the patent", "NBA web portal"),
    "bio.abroad": ("Form 10", "Declaration for plants from another country", "NBA web portal"),
    "bio.get_certificate": ("Form 11A", "Certificate of origin for cultivated plants", "Biodiversity Management Committee"),
    "bio.intimation": ("Form B", "Information before commercial use", "State Biodiversity Board"),
    "share.form_a": ("Form A", "Yearly statement of plants used", "Biodiversity web portal"),
    "licence.form": ("Form 24D", "Licence to manufacture", "State licensing authority, e-AUSHADHI"),
    "licence.loan": ("Form 24E", "Loan licence, only if another factory makes it", "State licensing authority, e-AUSHADHI"),
    "patent.fast": ("Form 18A", "Faster patent examination, optional", "Patent Office"),
}

DECIDES = {  # why a missing fact matters
    "use": "It decides the product type and the licence.", "recipe": "It decides the product type and the chance of a patent.",
    "process": "It decides the product type and the studies you need.", "same_use": "A new use needs proof of effectiveness.",
    "e1": "A poisonous ingredient needs a safety study, and it is not allowed in food.",
    "applicant": "Foreign and Indian applicants use different biodiversity forms.", "plants": "Cultivated plants with a certificate are exempt.",
    "special": "These plants have a much higher benefit share.", "patent": "A patent adds biodiversity steps.",
    "evidence": "For mixtures and extracts, the law asks for this proof.",
}


def build(raw: Dict[str, Any], turnover: Optional[float] = None, sales: Optional[float] = None) -> Dict[str, Any]:
    f = clean(raw)
    kind = product_type(f)
    bio = biodiversity(f)
    sections = [
        {"id": "type", "title": "Product type", "verdict": TYPES.get(kind["type"], "Not clear yet"),
         "level": "go" if kind["type"] else "stop" if kind["why"] else "care", "points": kind["why"]},
        {"id": "patent", "title": "Patent", **patent(f)},
        {"id": "biodiversity", "title": "Biodiversity permission", **{k: v for k, v in bio.items() if k != "exempt"}},
        {"id": "share", "title": "Benefit share", **benefit_share(f, bio, turnover, sales)},
        {"id": "licence", "title": "Licence to make and sell", **licence(f, kind["type"])},
        {"id": "claims", "title": "Ads and label", **claims(f, kind["type"])},
    ]
    used = {p["id"] for s in sections for p in s["points"]}
    asked = [q for q in QUESTIONS if all(f[k] in allowed for k, allowed in q["when"].items())]
    anchors = list(dict.fromkeys(a for s in sections for p in s["points"] for a in p["sources"]))
    sources = {}
    for anchor in anchors:
        passage = get_passage(anchor) or get_official(anchor)
        if passage is None:  # a point without its source must never reach the user
            raise LookupError(f"The Passport cites a passage that is not in the corpus: {anchor}")
        sources[anchor] = {**with_official_text(passage), "role": "cited", "quotes": []}
    unchecked = [a for a, s in sources.items() if s["kind"] == "summary" and not s["last_checked"]]
    return {
        "type": kind["type"], "facts": f, "sections": sections, "sources": sources,
        "forms": [dict(zip(("form", "purpose", "where"), row)) for id, row in FORMS.items() if id in used],
        "missing": [{"key": q["key"], "question": q["question"], "why": DECIDES[q["key"]]} for q in asked if f[q["key"]] == UNKNOWN],
        "unchecked": unchecked,
    }
