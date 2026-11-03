import re
import unicodedata

BULLET_PATTERN = r"(?:[★○●•▪◦‣·∙✓✔]|[-–—](?=\s|$))"


def clean_text(text: str) -> dict:
    if not isinstance(text, str):
        raise TypeError("Input must be a string")

    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
    text = re.sub(r"[​-‍﻿]", "", text)
    text = "".join(ch for ch in text if ch == "\n" or unicodedata.category(ch) != "Cc")

    cleaned_lines = []
    pending_bullet = False

    for line_no, line in enumerate(text.splitlines(), start=1):
        line = re.sub(r" {2,}", " ", line).strip()
        if not line:
            continue

        if re.fullmatch(BULLET_PATTERN, line):
            pending_bullet = True
            continue

        has_bullet = bool(re.match(rf"^{BULLET_PATTERN}", line))
        cleaned_line = re.sub(rf"^{BULLET_PATTERN}\s*", "", line, count=1).strip()
        if not cleaned_line:
            continue

        cleaned_lines.append({
            "line_no": line_no,
            "text": cleaned_line,
            "is_bullet": has_bullet or pending_bullet,
        })
        pending_bullet = False

    return {
        "cleaned_text": "\n".join(item["text"] for item in cleaned_lines),
        "lines": cleaned_lines,
    }
