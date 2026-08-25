#!/usr/bin/env python3
"""Extract all 209 unique Problem Statements from SIH 2026 HTML to Markdown."""

import re
import html
import os
import ftfy
from bs4 import BeautifulSoup, NavigableString

HTML_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "SIH-2026-PS-software.html")
OUTPUT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "SIH-2026-PS-software-extracted.md")

# Hardware duplicate PS IDs to skip (26210-26226 are duplicates of 26193-26209)
SKIP_PS_IDS = set(range(26210, 26227))


def fix_encoding(text):
    """Fix mojibake and encoding artifacts using ftfy."""
    if not text:
        return ""
    text = ftfy.fix_text(text)
    return text


def clean_text(text):
    """Clean extracted text: strip whitespace, normalize spaces."""
    if not text:
        return ""
    text = text.strip()
    text = re.sub(r'[ \t]+', ' ', text)
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text


def decode_entities(text):
    """Decode HTML entities, handling double-encoded ones."""
    if not text:
        return ""
    # First pass: decode standard entities
    text = html.unescape(text)
    # Second pass: catch double-encoded &amp;amp; -> &
    text = html.unescape(text)
    return text


def extract_description(td):
    """Extract description text from the modal description cell."""
    # Find all style-2 divs (skip the one inside the HTML comment)
    style_divs = td.find_all("div", class_="style-2")
    if not style_divs:
        return clean_text(decode_entities(td.get_text()))

    # Use the LAST style-2 div (the rendered one, not the comment)
    desc_div = style_divs[-1]

    # Convert <br> to newlines before extracting text
    for br in desc_div.find_all("br"):
        br.replace_with("\n")

    # Add bullet prefix to <li> elements
    for li in desc_div.find_all("li"):
        li.insert(0, NavigableString("\n- "))

    # Convert <b> tags to markdown bold
    for b in desc_div.find_all("b"):
        b.replace_with(f"**{b.get_text()}**")

    raw_text = desc_div.get_text()
    raw_text = decode_entities(raw_text)

    # Clean up excessive newlines but preserve paragraph breaks
    raw_text = re.sub(r'\n{3,}', '\n\n', raw_text)

    return raw_text.strip()


def extract_modal_fields(modal_div):
    """Extract all fields from a modal's settings table."""
    fields = {}
    table = modal_div.find("table", id="settings")
    if not table:
        return fields

    rows = table.find_all("tr")
    for row in rows:
        th = row.find("th")
        td = row.find("td")
        if not th or not td:
            continue

        label = clean_text(th.get_text())

        if "Description" in label:
            fields[label] = extract_description(td)
        elif "Youtube" in label or "Dataset" in label or "Contact" in label:
            a_tag = td.find("a")
            href = ""
            if a_tag:
                href = (a_tag.get("href") or "").strip()
            # Clean up space-only hrefs
            if href == " " or href == "":
                fields[label] = ""
            else:
                fields[label] = decode_entities(href)
        else:
            # For all other fields, get from the visible style-2 div
            style_div = td.find("div", class_="style-2")
            if style_div:
                val = clean_text(style_div.get_text())
            else:
                val = clean_text(td.get_text())
            fields[label] = decode_entities(val)

    return fields


def extract_all_ps(html_content):
    """Extract all problem statements from the HTML."""
    soup = BeautifulSoup(html_content, "html.parser")

    table = soup.find("table", id="dataTablePS")
    if not table:
        raise RuntimeError("Could not find dataTablePS table")

    tbody = table.find("tbody")
    if not tbody:
        raise RuntimeError("Could not find tbody in dataTablePS")

    rows = tbody.find_all("tr", recursive=False)
    print(f"Found {len(rows)} table rows")

    problem_statements = []
    skipped = []

    for idx, row in enumerate(rows):
        tds = row.find_all("td", recursive=False)
        if len(tds) < 8:
            print(f"  WARNING: Row {idx+1} has {len(tds)} columns, expected 8. Skipping.")
            continue

        sno = clean_text(tds[0].get_text())
        org_table = clean_text(tds[1].get_text())

        # Title cell: contains link + modal
        title_cell = tds[2]
        link = title_cell.find("a")
        title_from_link = clean_text(link.get_text()) if link else ""

        modal = title_cell.find("div", class_="modal")
        modal_fields = {}
        if modal:
            modal_fields = extract_modal_fields(modal)

        category = clean_text(tds[3].get_text())
        ps_number = clean_text(tds[4].get_text())
        ideas_count = clean_text(tds[5].get_text())
        theme_table = clean_text(tds[6].get_text())
        deadline = clean_text(tds[7].get_text())

        # Use modal fields as primary source
        ps_id_str = modal_fields.get("Problem Statement ID", "")
        ps_id = int(ps_id_str) if ps_id_str.isdigit() else 0

        # Skip hardware duplicates (26210-26226)
        if ps_id in SKIP_PS_IDS:
            skipped.append(ps_id)
            continue

        title = modal_fields.get("Problem Statement Title", title_from_link)
        organization = modal_fields.get("Organization", org_table)
        department = modal_fields.get("Department", "")
        modal_category = modal_fields.get("Category", category)
        modal_theme = modal_fields.get("Theme", theme_table)
        description = modal_fields.get("Description", "")
        youtube = modal_fields.get("Youtube Link", "")
        dataset = modal_fields.get("Dataset Link", "")
        contact = modal_fields.get("Contact info", "")

        ps = {
            "sno": len(problem_statements) + 1,
            "ps_id": ps_id,
            "ps_id_str": ps_id_str,
            "ps_number": ps_number,
            "title": title,
            "organization": organization,
            "department": department,
            "category": modal_category,
            "theme": modal_theme,
            "description": description,
            "youtube_link": youtube,
            "dataset_link": dataset,
            "contact_info": contact,
            "ideas_count": ideas_count,
            "deadline": deadline,
        }
        problem_statements.append(ps)

        if len(problem_statements) % 50 == 0:
            print(f"  Processed {len(problem_statements)} entries so far...")

    print(f"Extracted {len(problem_statements)} problem statements")
    if skipped:
        print(f"Skipped {len(skipped)} hardware duplicates: {skipped}")

    return problem_statements


def generate_markdown(problem_statements):
    """Generate the complete Markdown document."""
    lines = []
    lines.append("# SIH 2026 - Problem Statements (Software)")
    lines.append("")
    lines.append(f"> **Total Unique Problem Statements: {len(problem_statements)}**")
    lines.append(f">")
    lines.append(f"> Source: Smart India Hackathon 2026 Official Website")
    lines.append(f">")
    lines.append(f"> Extracted from: `SIH-2026-PS-software.html`")
    lines.append("")
    lines.append("---")
    lines.append("")

    # Theme summary
    themes = {}
    orgs = {}
    categories = {}
    for ps in problem_statements:
        t = ps["theme"]
        themes[t] = themes.get(t, 0) + 1
        o = ps["organization"]
        orgs[o] = orgs.get(o, 0) + 1
        c = ps["category"]
        categories[c] = categories.get(c, 0) + 1

    lines.append("## Summary")
    lines.append("")
    lines.append(f"| Metric | Count |")
    lines.append(f"|--------|-------|")
    lines.append(f"| Total Problem Statements | {len(problem_statements)} |")
    for c, n in sorted(categories.items(), key=lambda x: -x[1]):
        lines.append(f"| {c} | {n} |")
    lines.append(f"| Unique Themes | {len(themes)} |")
    lines.append(f"| Unique Organizations | {len(orgs)} |")
    lines.append("")

    lines.append("### Theme Distribution")
    lines.append("")
    lines.append("| Theme | Count |")
    lines.append("|-------|-------|")
    for t, c in sorted(themes.items(), key=lambda x: -x[1]):
        lines.append(f"| {t} | {c} |")
    lines.append("")

    lines.append("### Organization Distribution")
    lines.append("")
    lines.append("| Organization | Count |")
    lines.append("|--------------|-------|")
    for o, c in sorted(orgs.items(), key=lambda x: -x[1]):
        lines.append(f"| {o} | {c} |")
    lines.append("")
    lines.append("---")
    lines.append("")

    # Table of contents
    lines.append("## Table of Contents")
    lines.append("")
    lines.append("| S.No | PS Number | Problem Statement Title | Category | Theme |")
    lines.append("|:----:|-----------|------------------------|----------|-------|")
    for ps in problem_statements:
        title_short = ps["title"]
        if len(title_short) > 80:
            title_short = title_short[:77] + "..."
        lines.append(
            f"| {ps['sno']} | {ps['ps_number']} | {title_short} | {ps['category']} | {ps['theme']} |"
        )
    lines.append("")
    lines.append("---")
    lines.append("")

    # Detailed entries
    for ps in problem_statements:
        lines.append(f"## PS {ps['sno']}. {ps['ps_number']}")
        lines.append("")
        lines.append(f"### {ps['title']}")
        lines.append("")
        lines.append(f"| Field | Value |")
        lines.append(f"|-------|-------|")
        lines.append(f"| **Problem Statement ID** | {ps['ps_id_str']} |")
        lines.append(f"| **PS Number** | {ps['ps_number']} |")
        lines.append(f"| **Organization** | {ps['organization']} |")
        lines.append(f"| **Department** | {ps['department']} |")
        lines.append(f"| **Category** | {ps['category']} |")
        lines.append(f"| **Theme** | {ps['theme']} |")
        lines.append(f"| **Submitted Ideas** | {ps['ideas_count']} |")
        lines.append(f"| **Deadline for Idea Submission** | {ps['deadline']} |")
        if ps["youtube_link"]:
            lines.append(f"| **YouTube Link** | {ps['youtube_link']} |")
        if ps["dataset_link"]:
            lines.append(f"| **Dataset Link** | {ps['dataset_link']} |")
        if ps["contact_info"]:
            lines.append(f"| **Contact Info** | {ps['contact_info']} |")
        lines.append("")

        lines.append("### Description")
        lines.append("")
        if ps["description"]:
            lines.append(ps["description"])
        else:
            lines.append("*No description available.*")
        lines.append("")
        lines.append("---")
        lines.append("")

    return "\n".join(lines)


def main():
    print(f"Reading {HTML_FILE}...")
    with open(HTML_FILE, "r", encoding="utf-8") as f:
        raw_html = f.read()
    print(f"File size: {len(raw_html):,} characters")

    print("Fixing encoding artifacts with ftfy...")
    fixed_html = ftfy.fix_text(raw_html)

    print("Extracting problem statements...")
    problem_statements = extract_all_ps(fixed_html)

    print("Generating Markdown...")
    md_content = generate_markdown(problem_statements)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write(md_content)
    print(f"Written to {OUTPUT_FILE}")
    print(f"Output size: {len(md_content):,} characters")

    # Validation
    print(f"\n{'='*50}")
    print(f"VALIDATION")
    print(f"{'='*50}")
    print(f"Total entries extracted: {len(problem_statements)}")

    # Check ID range
    ids = [ps["ps_id"] for ps in problem_statements]
    expected_ids = list(range(26001, 26210))
    missing = set(expected_ids) - set(ids)
    extra = set(ids) - set(expected_ids)
    if missing:
        print(f"MISSING IDs: {sorted(missing)}")
    if extra:
        print(f"EXTRA IDs: {sorted(extra)}")
    if not missing and not extra:
        print(f"ID range check: PASS (26001-26209, all present)")

    # Check sequential numbering
    snos = [ps["sno"] for ps in problem_statements]
    if snos == list(range(1, len(problem_statements) + 1)):
        print(f"Sequential numbering: PASS")
    else:
        print(f"Sequential numbering: FAIL")

    # Check for empty descriptions
    empty_desc = [ps["ps_number"] for ps in problem_statements if not ps["description"].strip()]
    if empty_desc:
        print(f"Empty descriptions: {empty_desc}")
    else:
        print(f"Empty descriptions: None (all have descriptions)")

    # Print first and last entries as spot check
    print(f"\nFirst entry: PS {problem_statements[0]['ps_number']} - {problem_statements[0]['title'][:60]}...")
    print(f"Last entry:  PS {problem_statements[-1]['ps_number']} - {problem_statements[-1]['title'][:60]}...")


if __name__ == "__main__":
    main()
