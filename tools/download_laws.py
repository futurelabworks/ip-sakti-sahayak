"""Downloads the official law documents for IP-SAKTI Sahayak.

Run:  python download_laws.py
It needs no extra packages. Files go to a folder named ip-sakti-laws next to this script.
Run it again at any time: files that are already there and valid are skipped.
"""

import hashlib
import json
import shutil
import subprocess
import sys
import time
import urllib.request
from datetime import date
from pathlib import Path

FOLDER = Path(__file__).resolve().parent / "ip-sakti-laws"
BROWSER = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) IP-SAKTI-Sahayak student project"
WAIT = 2  # seconds between downloads, to be polite to the websites

# (file name, title, official link)
DOCUMENTS = [
    ("patents-act-1970.pdf", "Patents Act 1970",
     "https://indiacode.gov.in/server/api/core/bitstreams/9e02bd6e-8946-4131-9eec-b1a0dd71cf80/content"),
    ("patents-rules-2003.html", "Patents Rules 2003 with amendments to 15 March 2024",
     "https://ipindia.gov.in/acts/patent-rules-2003"),
    ("patents-amendment-rules-2024.pdf", "Patents (Amendment) Rules 2024",
     "https://ipindia.gov.in/storage/uploads/docs-operator/17e7b633-4b6f-4737-9408-8c8fe72c9cfc.pdf"),
    ("biological-diversity-act-2002.pdf", "Biological Diversity Act 2002 with the 2023 amendment (NBA reference copy)",
     "https://www.nbaindia.nic.in/sites/default/files/2026-11/cleanbdactA5.pdf"),
    ("biological-diversity-amendment-act-2023.pdf", "Biological Diversity (Amendment) Act 2023",
     "https://www.nbaindia.nic.in/sites/default/files/2026-11/BDAct_2023.pdf"),
    ("biological-diversity-rules-2024.pdf", "Biological Diversity Rules 2024",
     "https://www.nbaindia.nic.in/sites/default/files/2026-05/BD_Rules.pdf"),
    ("biological-diversity-amendment-rules-2025.pdf", "Biological Diversity (Amendment) Rules 2025",
     "https://www.nbaindia.nic.in/sites/default/files/2026-05/AmendmentBD_Rules.pdf"),
    ("abs-regulations-2025.pdf", "Benefit-sharing (ABS) Regulations 2025",
     "https://www.nbaindia.nic.in/sites/default/files/2026-07/GNABSREG_2025.pdf"),
    ("drugs-and-magic-remedies-act-1954.pdf", "Drugs and Magic Remedies Act 1954",
     "https://indiacode.gov.in/server/api/core/bitstreams/6381cc69-0b65-4e0f-9754-71f0f3bf91b7/content"),
    ("drugs-and-cosmetics-act-1940.pdf", "Drugs and Cosmetics Act 1940",
     "https://cdsco.gov.in/opencms/resources/UploadCDSCOWeb/2022/acts_and_rules/Drugs%20and%20Cosmetics%20Act,%201940.pdf"),
    ("drugs-rules-1945.pdf", "Drugs Rules 1945 (large file)",
     "https://cdsco.gov.in/opencms/resources/UploadCDSCOWeb/2022/drug_rules/Drugs%20Rules%201945_2024%2009.pdf"),
    ("ayurveda-aahara-regulations-2022.pdf", "Ayurveda Aahara Regulations 2022",
     "https://fssai.gov.in/docs/food-law/regulations/62789a20b54bdGazette_Notification_Ayurveda_Aahara_09_05_2022.pdf"),
    ("wipo-gratk-treaty-2024.pdf", "WIPO GRATK Treaty 2024",
     "https://www.wipo.int/edocs/mdocs/tk/en/gratk_dc/gratk_dc_7.pdf"),
    ("nagoya-protocol.pdf", "Nagoya Protocol",
     "https://www.cbd.int/abs/doc/protocol/nagoya-protocol-en.pdf"),
]


def is_valid(path: Path) -> bool:
    """A blocked download is often an error page saved under a .pdf name, so check the content."""
    if not path.exists() or path.stat().st_size < 5_000:
        return False
    data = path.read_bytes()
    if path.suffix == ".pdf":
        return b"%PDF" in data[:1024] and b"%%EOF" in data[-4096:]
    return b"<html" in data[:5000].lower() and b"patent" in data.lower()


def with_python(url: str, target: Path) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": BROWSER})
    with urllib.request.urlopen(request, timeout=60) as response, open(target, "wb") as file:
        shutil.copyfileobj(response, file)


def with_curl(url: str, target: Path) -> None:
    """Windows includes curl, which copes with some government sites that Python can't open."""
    curl = shutil.which("curl")
    if not curl:
        raise OSError("curl is not installed")
    subprocess.run([curl, "-fsSL", "--retry", "2", "--max-time", "600", "-A", BROWSER, "-o", str(target), url],
                   check=True, capture_output=True)


def download(url: str, target: Path) -> bool:
    partial = target.with_name("partial" + target.suffix)
    for method in (with_python, with_curl):
        try:
            method(url, partial)
            if is_valid(partial):
                partial.replace(target)
                return True
        except Exception:  # any failure means: try the next way, then list it for manual download
            pass
        finally:
            partial.unlink(missing_ok=True)
    return False


def main() -> int:
    FOLDER.mkdir(exist_ok=True)
    print(f"Saving to: {FOLDER}\n")
    manifest, failed = [], []
    for number, (name, title, url) in enumerate(DOCUMENTS, start=1):
        target = FOLDER / name
        print(f"[{number}/{len(DOCUMENTS)}] {title} ... ", end="", flush=True)
        if is_valid(target):
            print("already here")
        elif download(url, target):
            print(f"done ({target.stat().st_size / 1_000_000:.1f} MB)")
            time.sleep(WAIT)
        else:
            print("FAILED")
            failed.append((name, title, url))
            continue
        manifest.append({
            "file": name, "title": title, "source_url": url,
            "file_date": date.fromtimestamp(target.stat().st_mtime).isoformat(),
            "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
        })
    (FOLDER / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\n{len(manifest)} of {len(DOCUMENTS)} documents are ready.")
    if failed:
        print("\nPlease download these in your browser. Save each one in the folder above with the name shown,")
        print("then run this script again:\n")
        for name, title, url in failed:
            print(f"  {title}\n    Open:    {url}\n    Save as: {name}\n")
    else:
        print("Everything is ready. Tell Claude: laws downloaded")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
