"""Turns the downloaded law documents into clean text, one entry per section or rule.

Run:  pip install pdfplumber
      python extract_laws.py ip-sakti-laws ../backend/corpus/official
Footnotes, page headers, watermarks and the square brackets that mark amendments are left out.
Two scanning errors in the Drugs Rules are corrected ("Schedule E(l)" is E(1), "Mfg. Lie. No." is Mfg. Lic. No.).
Nothing else is changed.
"""

import json
import re
import sys
from pathlib import Path

import pdfplumber

MAX_CHARS = 1500  # longer sections are split at their sub-clauses so that search stays precise

HEADERS = re.compile(
    r"THE GAZETTE OF INDIA|भारत का|^\s*\[?PART I+.{0,8}SEC|^\s*GRATK/DC/7|^\s*page \d+\s*$|^\s*\d{1,3}\s*$|"
    r"^Nagoya Protocol on Access and Benefi|^Central Drugs Standard Control Organi[sz]ation, Ministry|^Page \d+ of \d+|^\s*[_*\s]+$", re.I)

# Each law: file, act name as cited in the app, jurisdiction, provision word, pages (1-based, inclusive),
# font sizes to keep, first and last provision, text after which the law starts, and where the text comes from.
LAWS = [
    dict(file="patents-act-1970.pdf", act="Patents Act 1970", side="IN", word="Section", sizes=(10.5, 13),
         start="it enacted by Parliament", last="163", stop=r"^\s*\[?THE SCHEDULE", split_clauses=["3"], as_on="2026-05-05",
         url="https://indiacode.gov.in/act/a49ad42b-f2dc-4ee2-9884-11ef0839798d/sections"),
    dict(file="biological-diversity-act-2002.pdf", act="Biological Diversity Act 2002", side="IN", word="Section",
         sizes=(10.5, 13), start="it enacted by Parliament", last="65", stop=r"^MINISTRY OF ENVIRONMENT", as_on="2023-08-03",
         titles={"4": "without approval of National Biodiversity Authority", "14": "Officers and employees of National Biodiversity Authority",
                 "21": "benefit sharing by National Biodiversity Authority", "22": "Establishment of State Biodiversity Board",
                 "9": "Conditions of service of Chairperson, members and Member- Secretary",
                 "13": "Committees of National Biodiversity Authority", "52A": "Appeal to National Green Tribunal",
                 "59A": "Act not to apply to certain persons", "63": "Power of State Government to make rules"},
         note="NBA reference copy that combines the Act and the 2023 amendment",
         url="https://www.nbaindia.nic.in/sites/default/files/2026-11/cleanbdactA5.pdf"),
    dict(file="biological-diversity-rules-2024.pdf", act="Biological Diversity Rules 2024", side="IN", word="Rule",
         sizes=(9.5, 13), start="hereby makes the following rules", last="26", stop=r"^\s*(THE )?FIRST SCHEDULE",
         as_on="2024-10-22", url="https://www.nbaindia.nic.in/sites/default/files/2026-05/BD_Rules.pdf"),
    dict(file="abs-regulations-2025.pdf", act="ABS Regulations 2025", side="IN", word="Regulation",
         sizes=(9.5, 13), start="hereby makes the following regulations", stop=r"^\s*FORM\s*[-–]?\s*A\b",
         as_on="2025-04-29", url="https://www.nbaindia.nic.in/sites/default/files/2026-07/GNABSREG_2025.pdf"),
    dict(file="drugs-and-magic-remedies-act-1954.pdf", act="Drugs and Magic Remedies Act 1954", side="IN",
         word="Section", sizes=(10.5, 13), start="it enacted by Parliament", last="16", schedule=r"^\s*\[?(THE )?SCHEDULE|^1\. Appendicitis", as_on="2026-04-15",
         url="https://indiacode.gov.in/act/a0e67f19-8e2e-4ba2-bde4-6354e5ff7dee/sections"),
    dict(file="drugs-and-cosmetics-act-1940.pdf", act="Drugs & Cosmetics Act 1940", side="IN", word="Section",
         sizes=(12.5, 15), only=r"3|33[A-P]{1,2}", as_on="2022-11-22",
         url="https://cdsco.gov.in/opencms/resources/UploadCDSCOWeb/2022/acts_and_rules/Drugs%20and%20Cosmetics%20Act,%201940.pdf"),
    dict(file="drugs-rules-1945.pdf", act="Drugs Rules 1945", side="IN", word="Rule", sizes=(12.5, 15), pages=(168, 207),
         start="PART XVI", only=r"15[1-9][A-Z]?|16[0-9][A-Z]?", first="150Z",
         tables={"158B": (179, 180, 181)}, as_on="2024-09-01",
         url="https://cdsco.gov.in/opencms/resources/UploadCDSCOWeb/2022/drug_rules/Drugs%20Rules%201945_2024%2009.pdf"),
    dict(file="ayurveda-aahara-regulations-2022.pdf", act="FSSAI Ayurveda Aahara 2022", side="IN", word="Regulation",
         sizes=(9.5, 13), start="hereby makes the following regulations", last="14", stop=r"^\s*\[?Schedule\s*[-–‘’']*\s*A.{0,25}$",
         as_on="2022-05-05",
         url="https://fssai.gov.in/docs/food-law/regulations/62789a20b54bdGazette_Notification_Ayurveda_Aahara_09_05_2022.pdf"),
    dict(file="wipo-gratk-treaty-2024.pdf", act="WIPO GRATK Treaty 2024", side="INT", word="Article",
         sizes=(10.5, 13), articles=True, status="not_in_force", as_on="2024-05-24",
         url="https://www.wipo.int/edocs/mdocs/tk/en/gratk_dc/gratk_dc_7.pdf"),
    dict(file="nagoya-protocol.pdf", act="Nagoya Protocol", side="INT", word="Article", sizes=(9, 13), columns=2,
         articles=True, as_on="2010-10-29", url="https://www.cbd.int/abs/doc/protocol/nagoya-protocol-en.pdf"),
]

HEADING = re.compile(r"^\s*\[?(\d{1,3}[A-Z]{0,2})\s?\.\s*(\[?[“\"]?[A-Z].*|\(1\) .*|7?\[\*+\].*)$")
ARTICLE = re.compile(r"^\s*ARTICLE\s+(\d{1,2})\s*$", re.I)
CLAUSE = re.compile(r"^\s*\[?\(([a-z]{1,2}|\d{1,2}[A-Z]?|[ivx]+)\)")
NEW_PARAGRAPH = re.compile(r"^\s*(\[?\((?:[a-z]{1,2}|\d{1,2}[A-Z]?|[ivx]+)\)|Provided|Explanation|Illustration|\d+\.\d+ )")

# "... referred to in sub-section" at the end of a line: the "(2)" on the next line is not a new paragraph.
REFERENCE = re.compile(r"\b(sub- ?section|sub- ?rule|sub- ?regulation|sub- ?clause|clause|section|rule|paragraph)s?$", re.I)


def pdf_lines(law: dict, path: Path) -> list[tuple[int, str]]:
    low, high = law["sizes"]
    lines = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            first, last = law.get("pages", (1, 10_000))
            if not first <= page.page_number <= last:
                continue
            body = page.filter(lambda o: o["object_type"] != "char" or (o["upright"] and low <= o["size"] <= high))
            width = page.width / law.get("columns", 1)
            for column in range(law.get("columns", 1)):
                area = body.crop((column * width, 0, (column + 1) * width, page.height))
                for line in (area.extract_text(x_tolerance=1.5) or "").split("\n"):
                    line = re.sub(r"^\s*\[ ?\[(\d+[A-Z]*)\.\]", r"\1.", line)
                    if line.strip() and not HEADERS.search(line):
                        lines.append((page.page_number, line.strip()))
            page.close()
    return lines


def order(number: str) -> tuple[int, str]:
    digits = re.match(r"\d+", number).group()
    return int(digits), number[len(digits):]


def join(lines: list[str]) -> str:
    text = ""
    for line in lines:
        if not text:
            text = line
        elif NEW_PARAGRAPH.match(line) and not REFERENCE.search(text):
            text += "\n" + line
        else:
            text += " " + line
    text = re.sub(r"―(.*?)‖", r"“\1”", text)
    text = re.sub(r"\[(?!Omitted)|(?<!Omitted)\](?!\s*Omitted)", "", text)
    return re.sub(r"[ \t]+", " ", text).strip()


def split_heading(text: str) -> tuple[str, str]:
    """'What are not inventions.—The following ...' -> title and body."""
    if re.match(r"^\(1\) These \w+ may be called", text):
        return "Short title and commencement", text
    text = re.sub(r"^([^\n(]{10,250}?):?\s+1\) (?=[A-Z])", r"\1\n(1) ", text)
    match = re.match(r"^\s*\[?(.{3,260}?)(?:\s*\.\s*[—–:-]+\s*|\s*[—–]{1,2}\s*|\s+-\s*(?=\(1\)|[A-Z])|-\s*(?=\(1\))|\.\s+(?=\(1\)|[A-Z]))(.*)$", text, re.S)
    if match and "\n" not in match.group(1):
        return match.group(1).strip(" .[]"), match.group(2).strip()
    first, _, rest = text.partition("\n")
    return first.strip(" .[]")[:200], rest.strip() or first


def split_numbered(law: dict, lines: list[tuple[int, str]]) -> list[dict]:
    if start := law.get("start"):
        found = [i for i, (_, line) in enumerate(lines) if start.lower() in line.lower()]
        if not found:
            raise SystemExit(f"{law['file']}: start text not found")
        # Some laws put "namely: -1. (1)" on one line, so the first rule starts mid-line.
        lines = lines[found[-1] if "hereby" in start else found[0]:]
    if first := re.search(r"namely\s*[:;]\s*[-–—]*\s*(1\s?\..*)$", lines[0][1]):
        lines[0] = (lines[0][0], first.group(1))
    sections, last, limit = [], order(law.get("first", "0")), order(law.get("last", "999"))
    in_heading = False
    for page, line in lines:
        if law.get("stop") and re.match(law["stop"], line, re.I) and ("last" not in law or last == limit):
            break
        if law.get("schedule") and last == limit and re.match(law["schedule"], line):
            if sections[-1]["number"] != "Schedule":
                sections.append({"number": "Schedule", "page": page, "lines": []})
            sections[-1]["lines"].append(line)
            continue
        match = HEADING.match(line)
        if match and last < order(match.group(1)) <= limit and order(match.group(1))[0] - last[0] <= 6 \
                and not (sections and sections[-1]["number"] == "Schedule"):
            last, in_heading = order(match.group(1)), False
            sections.append({"number": match.group(1), "page": page, "lines": [match.group(2)]})
        elif re.match(r"^\s*\[?(CHAPTER|PART)[ -]+[IVXLC]+", line):
            in_heading = True  # the capital-letter lines after "CHAPTER X" are its title, not law text
        elif sections and not (in_heading and line == line.upper() and not re.match(r"^\(?\d", line)):
            sections[-1]["lines"].append(line)
            in_heading = False
    return sections


def split_articles(lines: list[tuple[int, str]]) -> list[dict]:
    sections = []
    for page, line in lines:
        if line == "Article":  # the Nagoya Protocol prints the number separately, in a larger size
            line = f"Article {len(sections) + 1}"
        if re.match(r"^\s*(Annex$|\[?End of document)", line):
            break
        if match := ARTICLE.match(line):
            if sections and int(match.group(1)) != int(sections[-1]["number"]) + 1:
                continue
            if not sections and match.group(1) != "1":
                continue
            sections.append({"number": match.group(1), "page": page, "lines": []})
        elif sections:
            sections[-1]["lines"].append(line)
    return sections


def pieces(law: dict, number: str, body: str) -> list[tuple[str, str]]:
    """Returns (label suffix, text). Named clauses keep their letter; other long sections become parts."""
    paragraphs = body.split("\n")
    if number in law.get("split_clauses", []):
        out, intro, expected = [], [], "a"
        for p in paragraphs:
            match = re.match(r"^\s*\[?\(([a-z])\)", p)
            if match and match.group(1) >= expected:
                expected = chr(ord(match.group(1)) + 1)
                out.append([f"({match.group(1)})", p])
            elif out:
                out[-1][1] += "\n" + p
            else:
                intro.append(p)
        return [(suffix, "\n".join(intro + [text])) for suffix, text in out]
    if len(body) <= MAX_CHARS:
        return [("", body)]
    chunks = [""]
    for p in paragraphs:
        if chunks[-1] and len(chunks[-1]) + len(p) > MAX_CHARS:
            chunks.append("")
        chunks[-1] = f"{chunks[-1]}\n{p}".strip()
    return [("", c) for c in chunks]


def entries(law: dict, sections: list[dict]) -> list[dict]:
    out = []
    for s in sections:
        if law.get("only") and not re.fullmatch(law["only"], s["number"]):
            continue
        if "title" in s:
            title, body = s["title"], s["text"]
        elif law.get("articles"):
            n = next(i for i, x in enumerate(s["lines"]) if i and x != x.upper() or i == len(s["lines"]) - 1)
            title, body = " ".join(s["lines"][:n]).capitalize(), join(s["lines"][n:])
        elif s["number"] == "Schedule":
            title = "List of diseases, disorders and conditions"
            body = "\n".join(x for x in s["lines"] if not re.search(r"SCHEDULE|^S\. No\.", x))
            body = body.split("\nSTATEMENT OF OBJECTS")[0].replace("[See", "See").rstrip("]")
            body = re.sub(r"\n(Venereal[^\n]*)\n54\.\n", r"\n54. \1 ", body)
        elif s["number"] in law.get("titles", {}):
            text, end = join(s["lines"]), law["titles"][s["number"]]
            cut = text.index(end) + len(end)
            title, body = text[:cut], text[cut:].strip(" .:—–-―\n")
        else:
            title, body = split_heading(join(s["lines"]))
        if re.search(r"\] Omitted by|^\W*Omitted\W*$", title, re.I) or re.fullmatch(r"\W*(Omitted)?\W*", body):
            continue  # repealed provisions are left out so that they can never be cited
        label = s["number"] if s["number"] == "Schedule" else f"{law['word']} {s['number']}"
        label = s.get("label", label)
        parts = pieces(law, s["number"], body)
        for n, (suffix, text) in enumerate(parts, start=1):
            out.append({
                "id": re.sub(r"\W+", "_", f"official_{law['act']}_{label}{suffix}_{n}").strip("_").lower(),
                "act_name": law["act"], "provision": label + suffix, "title": title, "jurisdiction": law["side"],
                "part": 1 if suffix else n, "parts": 1 if suffix else len(parts),
                "status": law.get("status", "in_force"), "as_on": law["as_on"],
                "page": s.get("page"), "source_url": s.get("url", law["url"]), "text": text,
            })
    return out


def patent_rules(path: Path) -> list[dict]:
    """The Patents Rules come from the Patent Office website, one web page per rule."""
    law = dict(act="Patents Rules 2003", side="IN", word="Rule", as_on="2024-03-15", url="")
    sections = []
    for page in json.loads(path.read_text(encoding="utf-8")):
        lines = [x.strip() for x in page["text"].split("\n") if x.strip()]
        start = next((i for i, x in enumerate(lines) if re.match(r"^RULE\s?\d{1,3}[A-Z]{0,2}\s?\.", x)), None)
        if start is None:
            print("  no rule text on", page["url"])
            continue
        end = next((n for n, x in enumerate(lines) if n > start and x in ("Previous", "Home", "Next")), len(lines))
        blocks = []
        for line in lines[start:end]:  # a few pages hold more than one rule
            if match := re.match(r"^RULE\s?(\d{1,3}[A-Z]{0,2})\s?\.\s*(.*)$", line):
                blocks.append({"number": match.group(1), "label": f"Rule {match.group(1)}", "url": page["url"],
                               "lines": [match.group(2)] if match.group(2) else []})
            else:
                blocks[-1]["lines"].append(line)
        for b in blocks:
            title, *body = b.pop("lines")
            if body and body[0].lower().strip(" .") == title.lower().strip(" ."):
                body = body[1:]
            sections.append({**b, "title": title.capitalize().strip(" ."), "text": "\n".join(body)})
    return entries(law, sections)


def add_tables(law: dict, path: Path, rows: list[dict]) -> list[dict]:
    """Writes the table rows of a rule as text, because plain text extraction mixes up the columns."""
    out = list(rows)
    with pdfplumber.open(path) as pdf:
        for number, pages in law.get("tables", {}).items():
            label = f"{law['word']} {number}"
            parts = [r for r in out if r["provision"] == label]
            for page in pages:
                lines = []
                for table in pdf.pages[page - 1].extract_tables():
                    cells = [[re.sub(r"\s+", " ", c or "").strip() for c in row] for row in table]
                    if len(cells) < 4:
                        continue  # a header repeated at the page end
                    names = ["No.", *cells[0][1:5], *(f"Evidence: {x.lower()}" for x in cells[2][5:7])]
                    rows_kept = [row for row in cells[3:] if len([c for c in row if c]) > 5]
                    lines += [" | ".join(row) for row in [names, *rows_kept]]
                parts.append({**parts[0], "id": f"{parts[0]['id'][:-1]}t{page}", "page": page,
                              "text": f"Table on page {page}\n" + "\n".join(lines)})
            for n, part in enumerate(parts, start=1):
                part.update(part=n, parts=len(parts))
            first = out.index(parts[0])
            out = [r for r in out if r["provision"] != label]
            out[first:first] = parts
    return out


def phytopharmaceutical(path: Path) -> list[dict]:
    """The definition in Rule 2 of the Drugs Rules (page 3), which is outside the Ayurveda part."""
    with pdfplumber.open(path) as pdf:
        text = re.sub(r"\s+", " ", pdf.pages[2].filter(
            lambda o: o["object_type"] != "char" or 12.5 <= o["size"] <= 15).extract_text())
    body = re.search(r"\"Phytopharmaceutical drug.*?parenteral route\.", text).group().strip(" ]")
    law = next(x for x in LAWS if x["file"] == path.name)
    return entries({**law, "only": None}, [{"number": "2", "label": "Rule 2 (phytopharmaceutical drug)", "page": 3,
                                            "title": "Meaning of phytopharmaceutical drug", "text": body}])


def tidy_rate_tables(text: str) -> str:
    """The benefit-sharing table in the ABS Regulations: text extraction mixes its two header cells."""
    rows = re.compile(r"\s*table\s+Sl\. Annual turnover.*?\(1\) \(2\) \(3\)\s*1\. (Up to 5 crore) (Nil) 2\. (Above 5 crore to 50 crore) (0\.2%) "
                      r"3\. (Above 50 crore to 250 crore) (0\.4%) 4\. (Above 250 crore) (0\.6%)", re.S | re.I)
    header = ("\nAnnual turnover of the person (in Indian rupee) | Amount payable, as a percentage of annual gross "
              "ex-factory sale price of product excluding Government taxes")
    return rows.sub(lambda m: header + "".join(f"\n{m[i]} | {m[i + 1]}" for i in (1, 3, 5, 7)), text)


def apply_amendments(name: str, rows: list[dict]) -> list[dict]:
    """The Biological Diversity (Amendment) Rules 2025 replaced rule 19 from 1 November 2025."""
    if name != "biological-diversity-rules-2024.pdf":
        return rows
    new = {
        "part": 1, "parts": 1, "as_on": "2025-11-01", "page": 4,
        "source_url": "https://www.nbaindia.nic.in/sites/default/files/2026-05/AmendmentBD_Rules.pdf",
        "text": (
            "(1) Books containing the details of cultivated medicinal plants shall be maintained by the Biodiversity "
            "Management Committee in Form 11 in the web portal.\n"
            "(2) An application for obtaining certificate of origin under sub-section 2 of section 7 of the Act shall be "
            "made to the Biodiversity Management Committee along with the fee in Form 11A on web portal.\n"
            "(3) On the basis of the entries made in the books maintained under sub-rule (1), the certificate of origin "
            "shall be generated in the web portal in the Form ‘12’."),
    }
    old = [r for r in rows if r["provision"] == "Rule 19"]
    keep = [r for r in rows if r["provision"] != "Rule 19"]
    keep.insert(rows.index(old[0]), {**old[0], **new, "id": old[0]["id"]})
    return keep


def main(source: Path, target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    jobs = [(law["file"], lambda law=law: entries(law, (split_articles if law.get("articles") else
             lambda lines: split_numbered(law, lines))(pdf_lines(law, source / law["file"])))) for law in LAWS]
    if (source / "patents-rules-2003.json").exists():
        jobs.append(("patents-rules-2003.json", lambda: patent_rules(source / "patents-rules-2003.json")))
    for name, job in jobs:
        rows = apply_amendments(name, job())
        if law := next((x for x in LAWS if x["file"] == name and x.get("tables")), None):
            rows = phytopharmaceutical(source / name) + add_tables(law, source / name, rows)
        if name.startswith("drugs-rules"):
            rows = [{**r, "text": r["text"].replace("E(l)", "E(1)").replace("Mfg. Lie. No", "Mfg. Lic. No")} for r in rows]
        if name.startswith("abs-"):
            rows = [{**r, "text": tidy_rate_tables(r["text"])} for r in rows]
        out = target / (Path(name).stem + ".json")
        out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        labels = list(dict.fromkeys(r["provision"] for r in rows))
        print(f"{out.name}: {len(labels)} provisions, {len(rows)} entries ({labels[0]} to {labels[-1]})")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
