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
    "пятница": 4,
    "суббота": 5
}

def get_latest_pdf_url():
    resp = requests.get(URL, headers=HEADERS, timeout=20)
    resp.encoding = resp.apparent_encoding
    soup = BeautifulSoup(resp.text, "html.parser")
    pdf_links = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if href.lower().endswith(".pdf"):
            pdf_links.append(urljoin(URL, href))
    return pdf_links[0] if pdf_links else None

def parse_dt61(pdf_path):
    result = {"updated": datetime.now().strftime("%d.%m.%Y %H:%M"), "week": "", "days": {}}
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            week_match = re.search(r"Неделя\s*№\s*\d+\s*\([^)]+\)", text)
            if week_match:
                result["week"] = week_match.group(0)

            day_idx = None
            for d_name, idx in DAYS_MAP.items():
                if d_name in text.lower():
                    day_idx = idx
                    break

            tables = page.extract_tables()
            for table in tables:
                for r_idx, row in enumerate(table):
                    for c_idx, cell in enumerate(row):
                        if cell and "ДТ-61" in cell.replace(" ", ""):
                            pairs = []
                            for next_r in range(r_idx + 2, min(r_idx + 8, len(table))):
                                r_data = table[next_r]
                                if c_idx < len(r_data) and r_data[c_idx]:
                                    num_str = str(r_data[c_idx]).strip()
                                    if num_str.isdigit():
                                        subj = str(r_data[c_idx + 1] or "").strip() if c_idx + 1 < len(r_data) else ""
                                        info = str(r_data[c_idx + 2] or "").strip() if c_idx + 2 < len(r_data) else ""
                                        subj = re.sub(r"\s+", " ", subj)
                                        info = re.sub(r"\s+", " ", info)
                                        if subj:
                                            pairs.append({
                                                "num": int(num_str),
                                                "subject": SUBJECT_MAP.get(subj, subj),
                                                "teacher": info
                                            })
                            if pairs and day_idx is not None:
                                result["days"][str(day_idx)] = pairs
    return result

def main():
    pdf_url = get_latest_pdf_url()
    if not pdf_url:
        print("PDF не найден")
        return

    r = requests.get(pdf_url, headers=HEADERS, timeout=30)
    with open("latest.pdf", "wb") as f:
        f.write(r.content)

    try:
        with open("schedule.json", "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = {"updated": "", "week": "", "days": {}}

    new_data = parse_dt61("latest.pdf")
    if new_data["days"]:
        data["updated"] = new_data["updated"]
        if new_data["week"]:
            data["week"] = new_data["week"]
        data["days"].update(new_data["days"])
        with open("schedule.json", "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        print("Расписание успешно обновлено")

if __name__ == "__main__":
    main()
                              
