from rms.ingestion.sections import REPORT_SECTIONS

# Lower bound of each suitability band, on the semantic score (0-100), highest first.
SUITABILITY_BANDS = (("STRONG", 75.0), ("GOOD", 60.0), ("PARTIAL", 40.0), ("WEAK", 0.0))

# Dashboard score name -> JD scoring section it is measured on.
SCORE_SECTIONS = {"skills": "skills", "experience": "work_experience", "education": "education_qualification"}


def _percent(hits: int, total: int) -> float:
    return round(100 * hits / total, 2) if total else 0.0


def suitability(score: float) -> str:
    return next(band for band, floor in SUITABILITY_BANDS if score >= floor)


def summarize_scores(report: dict) -> dict:
    """Named dashboard scores, derived from the report so they always agree with the evidence.

    A section score is None when the JD has no lines in that section: there was nothing to measure.
    Works on reports saved before these fields existed.
    """
    by_section = {s["section"]: s for s in report["sections"]}
    scores = {"overall": report["semantic_score"]}
    for name, section in SCORE_SECTIONS.items():
        entry = by_section.get(section)
        scores[name] = entry["percentage"] if entry and entry["total"] else None
    return {"scores": scores, "suitability": suitability(report["semantic_score"])}


def missing_requirements(matches: list[dict]) -> list[dict]:
    """JD lines below the threshold, with the closest resume line as the nearest evidence."""
    return [
        {
            "jd_line": m["jd_line"],
            "jd_text": m["jd_text"],
            "jd_scoring_section": m["jd_scoring_section"],
            "closest_resume_line": m["resume_line"],
            "closest_resume_text": m["resume_text"],
            "similarity_score": m["similarity_score"],
        }
        for m in sorted(matches, key=lambda m: m["similarity_score"])
        if not m["semantic_match"]
    ]


def build_report(matches: list[dict], threshold: float) -> dict:
    matched = [m for m in matches if m["semantic_match"]]
    core = [m for m in matches if m["jd_scoring_section"] != "other"]
    core_matched = [m for m in core if m["semantic_match"]]

    sections = []
    for section in REPORT_SECTIONS:
        part = [m for m in matches if m["jd_scoring_section"] == section]
        hits = sum(m["semantic_match"] for m in part)
        sections.append({"section": section, "matched": hits, "total": len(part), "percentage": _percent(hits, len(part))})

    top_evidence, seen_lines = [], set()
    for match in sorted(matched, key=lambda m: m["similarity_score"], reverse=True):
        if match["resume_line"] in seen_lines:
            continue
        seen_lines.add(match["resume_line"])
        top_evidence.append(match)
        if len(top_evidence) == 5:
            break

    reused = {}
    for match in matched:
        if match["reuse_count"] > 1:
            entry = reused.setdefault(match["resume_line"], {
                "resume_line": match["resume_line"],
                "resume_text": match["resume_text"],
                "reuse_count": match["reuse_count"],
                "jd_lines": [],
            })
            entry["jd_lines"].append({"jd_line": match["jd_line"], "jd_text": match["jd_text"]})

    report = {
        "threshold": threshold,
        "semantic_score": _percent(len(matched), len(matches)),
        "matched_jd": len(matched),
        "total_jd": len(matches),
        "core_score": _percent(len(core_matched), len(core)),
        "core_matched": len(core_matched),
        "core_total": len(core),
        "sections": sections,
        "top_evidence": top_evidence,
        "missing_requirements": missing_requirements(matches),
        "reuse": {
            "unique_resume_lines_used": len({m["resume_line"] for m in matched}),
            "reused_resume_lines": len(reused),
            "max_reuse": max((m["reuse_count"] for m in matched), default=0),
            "details": sorted(reused.values(), key=lambda r: r["reuse_count"], reverse=True),
        },
    }
    report.update(summarize_scores(report))
    return report
