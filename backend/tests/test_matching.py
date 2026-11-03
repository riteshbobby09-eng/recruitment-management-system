import numpy as np

from rms.matching.matcher import match_requirements
from rms.matching.scoring import build_report


def _chunk(prefix, line, section="skills"):
    return {"chunk_id": f"{prefix}_{line}", "text": f"{prefix} text {line}", "start_line": line,
            "detailed_section": section, "scoring_section": section}


def _unit(*rows):
    m = np.array(rows, dtype=float)
    return m / np.linalg.norm(m, axis=1, keepdims=True)


def test_argmax_allows_reuse_and_reports_it():
    jd = [_chunk("jd", 1), _chunk("jd", 2), _chunk("jd", 3, "other")]
    resume = [_chunk("r", 10), _chunk("r", 20)]
    jd_emb = _unit([1, 0.05], [1, 0.1], [0, 1])
    resume_emb = _unit([1, 0], [0.3, 1])

    matches = match_requirements(jd, resume, jd_emb, resume_emb, threshold=0.70)

    assert [m["resume_line"] for m in matches] == [10, 10, 20]
    assert [m["semantic_match"] for m in matches] == [True, True, True]
    assert [m["reuse_count"] for m in matches] == [2, 2, 1]

    report = build_report(matches, 0.70)
    assert report["semantic_score"] == 100.0
    assert report["core_total"] == 2
    assert report["reuse"]["reused_resume_lines"] == 1
    assert report["reuse"]["details"][0]["jd_lines"][1]["jd_line"] == 2
    assert [e["resume_line"] for e in report["top_evidence"]] == [10, 20]


def test_threshold_excludes_weak_matches():
    jd = [_chunk("jd", 1), _chunk("jd", 2)]
    resume = [_chunk("r", 10)]
    matches = match_requirements(jd, resume, _unit([1, 0], [0.5, 1]), _unit([1, 0]), threshold=0.70)
    report = build_report(matches, 0.70)
    assert [m["semantic_match"] for m in matches] == [True, False]
    assert matches[1]["reuse_count"] == 0
    assert report["semantic_score"] == 50.0
    skills = next(s for s in report["sections"] if s["section"] == "skills")
    assert (skills["matched"], skills["total"]) == (1, 2)
