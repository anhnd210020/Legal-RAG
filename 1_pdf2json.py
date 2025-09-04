import os
import re
import json
import fitz  # PyMuPDF

def extract_law_id(filename):
    # ZZ_2020_69_20200406.pdf → 69-2020
    m = re.match(r"ZZ_(\d{4})_(\d+)_", filename)
    if m:
        return f"{m.group(2)}-{m.group(1)}"
    return os.path.splitext(filename)[0]

def extract_title(lines):
    # Look for first occurrence after "Z Á K O N" and "z" (date)
    zak_found = False
    date_found = False
    for idx, line in enumerate(lines):
        if not zak_found and re.search(r"\bZ Á K O N\b", line, re.IGNORECASE):
            zak_found = True
        elif zak_found and not date_found and re.search(r"\bz\b", line, re.IGNORECASE):
            date_found = True
        elif zak_found and date_found and line.strip():
            # Next non-empty line: usually title (may span multiple lines)
            title = line.strip()
            # Check if next lines are part of title (before 'Národná rada')
            next_idx = idx + 1
            while next_idx < len(lines) and not re.search(r"Národná rada", lines[next_idx], re.IGNORECASE):
                if lines[next_idx].strip():
                    title += " " + lines[next_idx].strip()
                next_idx += 1
            return title
    # Fallback: first big uppercase title-like line
    for line in lines:
        if len(line) > 8 and line == line.upper() and not re.match(r"^\d+$", line):
            return line.strip()
    return None

def extract_agency(lines):
    # Look for "Národná rada Slovenskej republiky sa uzniesla na tomto zákone:"
    agency_regex = r"(Národná rada[^:]*|Vláda[^:]*|Parlament[^:]*):?\s*(.+)?"
    for line in lines:
        m = re.search(agency_regex, line, re.IGNORECASE)
        if m:
            # Return full line or only agency name if possible
            content = m.group(0).strip()
            # Remove excessive trailing punctuation
            return content.rstrip(':.')
    # Fallback: first line with 'Národná rada' or 'Vláda'
    for line in lines:
        if "Národná rada" in line or "Vláda" in line:
            return line.strip()
    return None

def clean_text(text):
    # Remove pagination, excessive spaces, etc.
    text = re.sub(r"Strana\s*\d+", "", text, flags=re.IGNORECASE)
    text = re.sub(r"Zbierka zákonov Slovenskej republiky", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\n\s*\n+", "\n", text)
    text = re.sub(r" +", " ", text)
    return text.strip()

def parse_structure(cleaned):
    # Parse by Čl. (articles), then § Paragraphs
    articles = []
    article_pattern = r"(Čl\.\s+[^\n]+)"
    article_matches = [m for m in re.finditer(article_pattern, cleaned)]
    if not article_matches:
        # If no Čl., treat whole as one article
        paragraphs = parse_paragraphs(cleaned)
        articles.append({
            "name": "Main",
            "paragraphs": paragraphs
        })
        return articles
    for i, m in enumerate(article_matches):
        start = m.start()
        end = article_matches[i + 1].start() if i + 1 < len(article_matches) else len(cleaned)
        article_block = cleaned[start:end].strip()
        # Parse paragraphs for the article
        paragraphs = parse_paragraphs(article_block)
        articles.append({
            "name": m.group(1).strip(),
            "paragraphs": paragraphs
        })
    return articles

def parse_paragraphs(text):
    para_pattern = r"§\s*(\d+[a-zA-Z]*)\.?\s*(.*?)(?=§\s*\d+[a-zA-Z]*\.?|Čl\.|$)"
    paragraphs = []
    for pm in re.finditer(para_pattern, text, re.DOTALL):
        para_name = pm.group(1).strip()
        para_content = pm.group(2).strip()
        subsections = []
        subsec_pattern = r"\((\d+)\)\s*([^\(\)]+?)(?=\(\d+\)|$)"
        sub_matches = list(re.finditer(subsec_pattern, para_content, re.DOTALL))
        if sub_matches:
            for sm in sub_matches:
                sub_name = sm.group(1)
                sub_content = sm.group(2).strip()
                subsections.append({"name": sub_name, "content": sub_content})
        else:
            # Treat the whole paragraph as one subsection if none found
            if para_content:
                subsections = [{"name": None, "content": para_content}]
        paragraphs.append({
            "name": para_name,
            "subsections": subsections
        })
    return paragraphs

def process_pdf(pdf_path):
    doc = fitz.open(pdf_path)
    full_text = "\n".join([page.get_text() for page in doc])
    cleaned = clean_text(full_text)
    lines = [line.strip() for line in cleaned.splitlines() if line.strip()]
    # Extract fields
    title = extract_title(lines)
    agency = extract_agency(lines)
    structure = parse_structure(cleaned)
    return title, agency, structure

def process_folder(input_folder, output_folder):
    os.makedirs(output_folder, exist_ok=True)
    for fname in os.listdir(input_folder):
        if not fname.lower().endswith(".pdf"): continue
        pdf_path = os.path.join(input_folder, fname)
        law_id = extract_law_id(fname)
        print(f"Processing {fname} (law_id: {law_id})...")
        title, agency, structure = process_pdf(pdf_path)
        # Compose JSON
        json_struct = {
            "law_id": law_id,
            "title": title,
            "agency": agency,
            "structure": structure
        }
        out_path = os.path.join(output_folder, f"{law_id}.json")
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(json_struct, f, ensure_ascii=False, indent=2)
        print(f"Wrote {out_path}")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--input_folder", required=True, help="Folder containing input PDFs")
    parser.add_argument("--output_folder", required=True, help="Folder to save output JSONs")
    args = parser.parse_args()
    process_folder(args.input_folder, args.output_folder)