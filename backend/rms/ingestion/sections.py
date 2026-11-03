import re
from functools import lru_cache
from pathlib import Path

import yaml

SCORING_SECTIONS = ("skills", "education_qualification", "work_experience")
REPORT_SECTIONS = (*SCORING_SECTIONS, "other")


def normalize_heading(line_text: str) -> str:
    heading = re.sub(r"\s*[:：]\s*$", "", line_text).strip().upper()
    return re.sub(r"\s+", " ", heading)


@lru_cache(maxsize=4)
def load_section_aliases(path: Path) -> dict[str, str]:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    aliases: dict[str, str] = {}
    for section, headings in raw.items():
        for heading in headings:
            key = normalize_heading(heading)
            if aliases.get(key, section) != section:
                raise ValueError(f"Heading '{heading}' is mapped to both '{aliases[key]}' and '{section}'.")
            aliases[key] = section
    return aliases


def assign_sections(cleaned_document: dict, aliases: dict[str, str]) -> list[dict]:
    current_section = "other"
    sectioned_lines = []

    for item in cleaned_document["lines"]:
        detected = aliases.get(normalize_heading(item["text"]))
        if detected:
            current_section = detected
            continue

        sectioned_lines.append({
            "line_no": item["line_no"],
            "text": item["text"],
            "is_bullet": item["is_bullet"],
            "detailed_section": current_section,
            "scoring_section": current_section if current_section in SCORING_SECTIONS else "other",
        })

    return sectioned_lines
