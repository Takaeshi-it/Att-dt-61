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
                result["week"] = week_match.group(0).replace("\n", " ")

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

            # Вырезаем строго область блока ДТ-61 по координатам на листе
            x_center = (target_word["x0"] + target_word["x1"]) / 2
            crop_box = (
                max(0, x_center - 110),
                max(0, target_word["top"] - 5),
                min(page.width, x_center + 110),
                min(page.height, target_word["bottom"] + 165)
            )
            cropped = page.crop(crop_box)
            tables = cropped.extract_tables()

            pairs = []
            for table in tables:
                for row in table:
                    clean_row = [re.sub(r"\s+", " ", str(c or "")).strip() for c in row]
                    if clean_row and clean_row[0].isdigit():
                        num = int(clean_row[0])
                        subj = clean_row[1] if len(clean_row) > 1 else ""
                        info = clean_row[2] if len(clean_row) > 2 else ""
                        if subj:
                            pairs.append({
                                "num": num,
                                "subject": SUBJECT_MAP.get(subj, subj),
                                "teacher": info
                            })
            if pairs:
                result["days"][str(day_idx)] = pairs
                break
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
        print("Расписание ДТ-61 успешно обновлено")

if __name__ == "__main__":
    main()
    
