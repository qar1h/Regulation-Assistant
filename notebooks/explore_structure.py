"""Corpus-wide structural fingerprint. Exploration only -- not the parser."""
import re, json, pathlib, unicodedata
from bs4 import BeautifulSoup
import pandas as pd

RAW = pathlib.Path("data/raw/circulars")
targets = pd.read_csv("data/lists/pilot_targets.csv")
targets["doc_id"] = targets.doc_id.astype(str)
meta = targets.set_index("doc_id")[["date_iso", "circular_number", "title", "source_list"]].to_dict("index")

SUPER = {
    "in supersession of":     re.compile(r"(?i)in supersession of"),
    "in partial modification":re.compile(r"(?i)in partial modification of"),
    "stands/stand repealed":  re.compile(r"(?i)stands?\s+repealed"),
    "shall stand withdrawn":  re.compile(r"(?i)shall stand withdrawn"),
    "hereby rescinds/repeals":re.compile(r"(?i)hereby\s+(?:rescind|repeal)"),
    "shall be substituted":   re.compile(r"(?i)shall be substituted"),
    "stands withdrawn":       re.compile(r"(?i)stands?\s+withdrawn"),
    "are/is withdrawn":       re.compile(r"(?i)\b(?:are|is)\s+withdrawn"),
    "shall cease to":         re.compile(r"(?i)shall cease to"),
    "no longer valid":        re.compile(r"(?i)no longer\s+(?:valid|applicable|in force)"),
}
EFFECTIVE = re.compile(r"(?i)(with effect from|w\.e\.f|come into force|comes into force|"
                       r"come into effect|shall be effective|effective from|shall come into operation)")

rows = []
for f in sorted(RAW.glob("*.html")):
    doc_id = f.stem
    html = f.read_text(encoding="utf-8", errors="replace")
    soup = BeautifulSoup(html, "lxml")

    t = soup.find("table", class_="td")
    container = t if t is not None else soup.find("div", id="NotificationUser")
    body = container.get_text(" ", strip=True) if container is not None else ""
    body = unicodedata.normalize("NFKC", body).replace("\u00a0", " ")
    page_text = soup.get_text(" ", strip=True)

    style = (t.get("style") or "") if t is not None else ""
    wm = re.search(r"images/(Withdrawn[^)\s;]*)", style)

    # banner: red-coloured span/font near the top of the content
    banner_el, banner_txt, banner_href = None, "", ""
    if container is not None:
        for el in container.find_all(["span", "font", "p", "div"], limit=40):
            st = (el.get("style") or "") + " " + (el.get("color") or "")
            if re.search(r"(?i)color:\s*red|color=.red", st) or (el.name == "font" and el.get("color")):
                txt = el.get_text(" ", strip=True)
                if re.search(r"(?i)repeal|withdraw|supersed", txt):
                    banner_el = f"{el.name}.{'.'.join(el.get('class') or [])}"
                    holder = el.find_parent("p") or el
                    banner_txt = " ".join(holder.get_text(" ", strip=True).split())[:300]
                    a = holder.find("a", href=True) or el.find_next("a", href=True)
                    if a and "NotificationUser.aspx" in a.get("href", ""):
                        banner_href = a["href"]
                    break

    ps = container.find_all("p") if container is not None else []
    heads = [p for p in ps if p.get("class") and "head" in p.get("class")]

    # how is the reference paragraph found, and is there a class="head" title?
    ref_p_idx = -1
    for i, p in enumerate(ps[:6]):
        if re.match(r"\s*RBI/\d{4}-\d{2,4}/", p.get_text(" ", strip=True)):
            ref_p_idx = i
            break
    ref_p = ps[ref_p_idx] if ref_p_idx >= 0 else None
    has_br_in_ref = bool(ref_p and ref_p.find("br"))
    date_p = None
    for p in ps[:8]:
        if p.get("align") == "right" and re.search(r"\d{4}", p.get_text(strip=True)):
            date_p = p
            break

    sup_hits = {k: len(v.findall(body)) for k, v in SUPER.items()}
    m = meta.get(doc_id, {})
    rows.append({
        "doc_id": doc_id,
        "date_iso": m.get("date_iso", ""),
        "year": (m.get("date_iso", "") or "")[:4],
        "source_list": m.get("source_list", ""),
        "bytes": f.stat().st_size,
        "has_table_td": t is not None,
        "has_div_notificationuser": soup.find("div", id="NotificationUser") is not None,
        "n_p": len(ps),
        "n_p_head": len(heads),
        "ref_p_idx": ref_p_idx,
        "ref_has_br": has_br_in_ref,
        "has_right_aligned_date": date_p is not None,
        "date_text": date_p.get_text(" ", strip=True)[:40] if date_p is not None else "",
        "n_p_footnote": len([p for p in ps if p.get("class") and "footnote" in p.get("class")]),
        "n_font_tags": len(container.find_all("font")) if container is not None else 0,
        "n_nested_tables": len(container.find_all("table")) if container is not None else 0,
        "body_chars": len(body),
        "page_chars": len(page_text),
        "watermark": wm.group(1) if wm else "",
        "has_watermark": bool(wm),
        "banner_el": banner_el or "",
        "banner_txt": banner_txt,
        "banner_href_id": (re.search(r"Id=(\d+)", banner_href).group(1) if banner_href else ""),
        "has_banner": bool(banner_txt),
        "any_supersession_lang": any(sup_hits.values()),
        "n_effective_sentences": len(EFFECTIVE.findall(body)),
        **{f"sup::{k}": v for k, v in sup_hits.items()},
    })

df = pd.DataFrame(rows)
df.to_csv("data/notes/structure_scan.csv", index=False)
print("wrote data/notes/structure_scan.csv", df.shape)
