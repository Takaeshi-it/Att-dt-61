import json
import re
from datetime import datetime
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup
import pdfplumber

URL = "http://атт.спб.рф/studentu/ochn"
HEADERS = {"User-Agent": "Mozilla/5.0"}

SUBJECT_MAP = {
    "Математик": "Математика",
    "РусскЯзык": "Русский язык",
    "Литератур": "Литература",
    "Физкульту": "Физкультура",
    "Информат": "Информатика",
    "КлассЧас": "Классный час",
    "Биология": "Биология",
    "Химия": "Химия",
    "Физика": "Физика",
    "История": "История",
    "Обществоз": "Обществознание",
    "Географи": "География",
    "ИнострЯз": "Иностранный язык",
    "ОБЗР": "ОБЗР",
    "ВведСпе": "Введение в специальность",
    "ВведСпец": "Введение в специальность"
}

DAYS_MAP = {
    "понедельник": 0,
    "вторник": 1,
    "среда": 2,
    "четверг": 3,
    "пятница": 4
}

def format_subject(raw_subj):
    clean = raw_subj.strip()
    is_lab = False
    if re.match(r"^(л\s*/\s*|л\.?\s*р\.?\s*|лаб\.?\s+)", clean, flags=re.IGNORECASE):
        is_lab = True
        clean = re.sub(r"^(л\s*/\s*|л\.?\s*р\.?\s*|лаб\.?\s+)", "", clean, flags=re.IGNORECASE).strip()

    matched = SUBJECT_MAP.get(clean)
    if not matched:
        for k, v in SUBJECT_MAP.items():
            if clean.lower().startswith(k.lower()[:6]):
                matched = v
                break
    final_name = matched if matched else clean.capitalize()
    return (f"{final_name} (лаб.)" if is_lab else final_name), is_lab

def get_recent_pdf_urls(limit=8):
    resp = requests.get(URL, headers=HEADERS, timeout=20)
    resp.encoding = resp.apparent_encoding
    soup = BeautifulSoup(resp.text, "html.parser")
    pdf_links = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if href.lower().endswith(".pdf"):
            full_url = urljoin(URL, href)
            if full_url not in pdf_links:
                pdf_links.append(full_url)
    return pdf_links[:limit]

def parse_dt61_from_pdf(pdf_path):
    found_days = {}
    week_str = ""
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            week_match = re.search(r"Неделя\s*№\s*\d+\s*\([^)]+\)", text)
            if week_match:
                week_str = week_match.group(0).replace("\n", " ")

            day_idx = None
            for d_name, idx in DAYS_MAP.items():
                if d_name in text.lower():
                    day_idx = idx
                    break

            words = page.extract_words()
            target_word = None
            for w in words:
                if "ДТ-61" in w["text"].replace(" ", ""):
                    target_word = w
                    break

            if not target_word or day_idx is None:
                continue

            x_center = (target_word["x0"] + target_word["x1"]) / 2
            crop_box = (
                max(0, x_center - 115),
                max(0, target_word["top"] - 5),
                min(page.width, x_center + 115),
                min(page.height, target_word["bottom"] + 175)
            )
            cropped = page.crop(crop_box)
            tables = cropped.extract_tables()

            pairs = []
            for table in tables:
                for row in table:
                    clean_row = [re.sub(r"\s+", " ", str(c or "")).strip() for c in row]
                    if clean_row and clean_row[0].isdigit():
                        num = int(clean_row[0])
                        raw_subj = clean_row[1] if len(clean_row) > 1 else ""
                        info = clean_row[2] if len(clean_row) > 2 else ""
                        if raw_subj:
                            subj_name, is_lab = format_subject(raw_subj)
                            pairs.append({
                                "num": num,
                                "subject": subj_name,
                                "teacher": info,
                                "is_lab": is_lab
                            })
            if pairs:
                found_days[str(day_idx)] = pairs
    return week_str, found_days

def main():
    pdf_urls = get_recent_pdf_urls(limit=8)
    if not pdf_urls:
        return

    try:
        with open("schedule.json", "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = {"updated": "", "week": "", "days": {}}

    updated_any = False
    for idx, url in enumerate(pdf_urls):
        r = requests.get(url, headers=HEADERS, timeout=30)
        fname = f"temp_{idx}.pdf"
        with open(fname, "wb") as f:
            f.write(r.content)

        week_str, found_days = parse_dt61_from_pdf(fname)
        if found_days:
            if week_str:
                data["week"] = week_str
            for d_key, pairs in found_days.items():
                if d_key not in data["days"] or idx < 2:
                    data["days"][d_key] = pairs
            updated_any = True

    if updated_any:
        data["updated"] = datetime.now().strftime("%d.%m.%Y %H:%M")
        with open("schedule.json", "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()
    
