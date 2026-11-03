import io

from docx import Document

from rms.config import get_settings
from rms.ingestion.clean import clean_text
from rms.ingestion.extract import extract_text
from rms.ingestion.metadata import build_candidate_metadata
from rms.ingestion.sections import assign_sections, load_section_aliases


def test_clean_text_strips_bullets_and_keeps_line_numbers():
    result = clean_text("SKILLS:\n•\nPython\n- SQL\n\n  Docker   and  K8s ")
    assert [l["text"] for l in result["lines"]] == ["SKILLS:", "Python", "SQL", "Docker and K8s"]
    assert [l["is_bullet"] for l in result["lines"]] == [False, True, True, False]
    assert result["lines"][1]["line_no"] == 3


def test_section_aliases_load_without_conflicts():
    aliases = load_section_aliases(get_settings().section_aliases_file)
    assert aliases["TECHNICAL SKILLS"] == "skills"
    assert aliases["QUALIFICATIONS"] == "education_qualification"
    assert aliases["CERTIFICATIONS"] == aliases["CERTIFICATION"] == "certifications"


def test_assign_sections_maps_unscored_sections_to_other():
    aliases = load_section_aliases(get_settings().section_aliases_file)
    lines = assign_sections(clean_text("Intro line\nSkills:\nPython\nProjects\nChatbot"), aliases)
    assert [(l["text"], l["scoring_section"]) for l in lines] == [
        ("Intro line", "other"), ("Python", "skills"), ("Chatbot", "other"),
    ]
    assert lines[2]["detailed_section"] == "projects"


def test_docx_extraction_includes_tables_in_body_order():
    document = Document()
    document.add_paragraph("SKILLS")
    table = document.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "Python"
    table.rows[0].cells[1].text = "Kubernetes"
    document.add_paragraph("EDUCATION")
    buffer = io.BytesIO()
    document.save(buffer)
    assert extract_text(buffer.getvalue(), "cv.docx").splitlines() == ["SKILLS", "Python", "Kubernetes", "EDUCATION"]


def test_candidate_metadata():
    meta = build_candidate_metadata(
        "Minimum 5 years of experience in networking.",
        "Asha Rao\nasha.rao@mail.com\n6 years of professional experience in BGP.",
    )
    assert meta["jd_min_experience"] == 5.0
    assert meta["candidate_experience"] == 6.0
    assert meta["experience_status"] == "MEETS_MINIMUM"
    assert meta["candidate_email"] == "asha.rao@mail.com"
