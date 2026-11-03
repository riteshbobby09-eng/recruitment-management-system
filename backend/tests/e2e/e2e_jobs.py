"""End-to-end check of job openings against a running backend (real BGE model). Use a separate test database:

    DATA_DIR=/tmp/rms-e2e uvicorn rms.api.main:app --port 8001
    RMS_API=http://localhost:8001/api python tests/e2e/e2e_jobs.py

It fills all four job openings with sample JDs, so never point it at real data."""
import io
import os
import sys
import time

import requests
from docx import Document

API = os.environ.get("RMS_API", "http://localhost:8000/api")
results = []


def check(name, condition, detail=""):
    results.append((name, bool(condition)))
    print(("PASS " if condition else "FAIL ") + name + (f"  [{detail}]" if detail else ""))


def docx(*lines):
    d = Document()
    for line in lines:
        d.add_paragraph(line)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


JDS = {
    1: ("network_jd.docx", docx("Senior Network Engineer", "Skills", "Hands-on experience with BGP and OSPF routing protocols",
                                "Configuration of Cisco and Juniper routers and switches", "Network automation using Python and Ansible",
                                "Experience", "Minimum 5+ years of network engineering experience", "Education", "Bachelor's degree in Computer Science or Electronics")),
    2: ("ds_jd.docx", docx("Data Scientist", "Skills", "Strong Python, pandas and scikit-learn", "SQL and data warehousing",
                           "Experience deploying models with MLOps tools", "Experience", "Minimum 3+ years of data science experience",
                           "Education", "Master's degree in Statistics or Computer Science")),
    3: ("hr_jd.docx", docx("HR Operations Specialist", "Skills", "HRIS administration in Workday or SAP SuccessFactors",
                           "Payroll processing and compliance", "Employee onboarding and offboarding", "Experience",
                           "Minimum 4+ years of HR operations experience", "Education", "MBA in Human Resources")),
    4: ("backend_jd.docx", docx("Backend Developer", "Skills", "Python with FastAPI or Django", "PostgreSQL and Redis",
                                "Docker and Kubernetes on Azure", "Experience", "Minimum 3+ years of backend development",
                                "Education", "Bachelor's degree in Computer Science")),
}
RESUMES = {
    "net_a.docx": docx("Asha Network", "asha.network@gmail.com", "Summary", "Network engineer with 6 years of experience.",
                       "Skills", "Routing: BGP, OSPF, EIGRP", "Vendors: Cisco IOS-XE, Juniper Junos", "Automation: Python, Ansible",
                       "Education", "B.Tech in Electronics"),
    "net_b.docx": docx("Bilal Support", "bilal.support@gmail.com", "Summary", "Desktop support engineer with 2 years of experience.",
                       "Skills", "Windows troubleshooting", "Basic VLAN configuration", "Education", "Diploma in Electronics"),
    "net_c.docx": docx("Chen Routing", "chen.routing@gmail.com", "Summary", "Senior network engineer with 9 years of experience.",
                       "Skills", "BGP, OSPF and MPLS", "Juniper MX and Cisco Nexus switches", "Ansible and Python automation",
                       "Education", "B.E. in Computer Science"),
    "ds_a.docx": docx("Dev Analyst", "dev.analyst@gmail.com", "Summary", "Data scientist with 4 years of experience.",
                      "Skills", "Python, pandas, scikit-learn", "SQL and Snowflake", "MLflow model deployment", "Education", "M.Sc. in Statistics"),
    "ds_b.docx": docx("Esha Junior", "esha.junior@gmail.com", "Summary", "Analyst with 1 year of experience.",
                      "Skills", "Excel dashboards", "Basic SQL", "Education", "B.Com"),
    "hr_a.docx": docx("Farah People", "farah.people@gmail.com", "Summary", "HR operations specialist with 5 years of experience.",
                      "Skills", "Workday HRIS administration", "Payroll compliance", "Onboarding programs", "Education", "MBA in HR"),
    "be_a.docx": docx("Gita Backend", "gita.backend@gmail.com", "Summary", "Backend developer with 4 years of experience.",
                      "Skills", "Python, FastAPI, Django", "PostgreSQL, Redis", "Docker, Kubernetes, Azure AKS", "Education", "B.Tech in Computer Science"),
}


def put_jd(slot, filename, data, replace=False, title=""):
    return requests.put(f"{API}/jobs/{slot}/jd", files={"jd": (filename, data)}, data={"replace": str(replace).lower(), "title": title})


def evaluate(slot, name):
    return requests.post(f"{API}/jobs/{slot}/cases", files={"resume": (name, RESUMES[name])})


for _ in range(90):
    try:
        if requests.get(f"{API}/health", timeout=2).json()["models_loaded"]:
            break
    except requests.RequestException:
        pass
    time.sleep(2)

jobs = requests.get(f"{API}/jobs").json()
check("4 job openings exist and start empty", [j["status"] for j in jobs] == ["NO_JD"] * 4)

r = evaluate(1, "net_a.docx")
check("evaluating before a JD is uploaded is refused", r.status_code == 400, r.json().get("detail"))

for slot, (filename, data) in JDS.items():
    r = put_jd(slot, filename, data)
    check(f"opening {slot}: JD saved", r.status_code == 200 and r.json()["status"] == "ACTIVE", r.json().get("title"))

titles = {j["slot"]: j["title"] for j in requests.get(f"{API}/jobs").json()}
check("job titles read from each JD", titles == {1: "Senior Network Engineer", 2: "Data Scientist", 3: "HR Operations Specialist", 4: "Backend Developer"}, titles)

r = put_jd(2, "network_copy.docx", JDS[1][1], replace=True)
check("same JD cannot be active in two openings", r.status_code == 400, r.json().get("detail"))

plan = {1: ["net_a.docx", "net_b.docx", "net_c.docx"], 2: ["ds_a.docx", "ds_b.docx"], 3: ["hr_a.docx"], 4: ["be_a.docx"]}
cases = {}
for slot, names in plan.items():
    for name in names:
        r = evaluate(slot, name)
        ok = r.status_code == 200
        cases[(slot, name)] = r.json() if ok else None
        check(f"opening {slot}: evaluated {name}", ok, f"{r.json()['report']['semantic_score']}%" if ok else r.text[:120])

jobs = {j["slot"]: j for j in requests.get(f"{API}/jobs").json()}
for slot, names in plan.items():
    evaluated = [c for (s, _), c in cases.items() if s == slot and c]
    check(f"opening {slot}: every resume used this opening's JD and is tagged to it",
          all(c["jd_doc_id"] == jobs[slot]["jd"]["jd_doc_id"] and c["job_id"] == slot for c in evaluated))
    check(f"opening {slot}: candidate count = {len(names)}", jobs[slot]["candidates"] == len(names), jobs[slot]["candidates"])

strong, weak = cases[(1, "net_a.docx")]["report"]["semantic_score"], cases[(1, "net_b.docx")]["report"]["semantic_score"]
check("matching ranks the strong network resume above the weak one", strong > weak, f"{strong}% vs {weak}%")

for (slot, name), c in cases.items():
    report = c["report"]
    matched = sum(m["semantic_match"] for m in c["matches"])
    jd_lines = {m["jd_text"] for m in c["matches"]}
    consistent = (report["matched_jd"] == matched and report["total_jd"] == len(c["matches"])
                  and all(m["semantic_match"] == (m["similarity_score"] >= report["threshold"]) for m in c["matches"])
                  and all(m["jd_text"] in jd_lines for m in report["missing_requirements"]))
    check(f"evidence consistent with score: opening {slot} / {name}", consistent)

r = evaluate(2, "net_a.docx")
cross = r.json()
check("same resume in another opening = separate record with that opening's JD",
      r.status_code == 200 and cross["id"] != cases[(1, "net_a.docx")]["id"] and cross["job_id"] == 2
      and cross["jd_doc_id"] == jobs[2]["jd"]["jd_doc_id"],
      f"opening 1 {strong}% vs opening 2 {cross['report']['semantic_score']}%")
again = evaluate(1, "net_a.docx").json()
check("re-evaluating within an opening updates its own record", again["id"] == cases[(1, "net_a.docx")]["id"])

new_jd = docx("Network Security Engineer", "Skills", "Palo Alto firewall policy management", "BGP routing", "Experience", "Minimum 6+ years of network security")
r = put_jd(1, "netsec_jd.docx", new_jd)
check("replacing a JD without confirmation is refused", r.status_code == 409, r.json().get("detail"))
r = put_jd(1, "netsec_jd.docx", new_jd, replace=True)
job1 = r.json()
check("replacing with confirmation works and keeps the old JD in history",
      r.status_code == 200 and job1["jd"]["filename"] == "netsec_jd.docx" and [p["filename"] for p in job1["previous_jds"]] == ["network_jd.docx"])
check("earlier candidates of opening 1 are kept after replacement", job1["candidates"] == 3 and job1["candidates_current_jd"] == 0)
r = evaluate(1, "net_c.docx")
check("new evaluations use the replacement JD", r.json()["jd_doc_id"] == job1["jd"]["jd_doc_id"] and r.json()["jd_filename"] == "netsec_jd.docx")

for slot in (1, 2, 3, 4):
    scoped = requests.get(f"{API}/cases", params={"job_id": slot}).json()
    stats = requests.get(f"{API}/analytics", params={"job_id": slot}).json()
    check(f"opening {slot}: cases and analytics contain only this opening",
          scoped and all(c["job_id"] == slot for c in scoped) and stats["kpis"]["evaluations"] == len(scoped), len(scoped))
total = requests.get(f"{API}/analytics").json()["kpis"]["evaluations"]
check("all-openings analytics adds up", total == sum(len(requests.get(f"{API}/cases", params={"job_id": s}).json()) for s in (1, 2, 3, 4)), total)

case_id = cases[(2, "ds_a.docx")]["id"]
r = requests.post(f"{API}/cases/{case_id}/qa", json={"question": "Does the candidate know scikit-learn?"})
check("Ask AI without an OpenRouter key gives a clear setup message", r.status_code == 409 and "OpenRouter" in r.json()["detail"], r.json()["detail"][:80])
r = requests.post(f"{API}/cases/{case_id}/invite/draft", json={"candidate_name": "Dev Analyst", "candidate_email": "dev.analyst@gmail.com",
                                                              "panel_emails": ["panel@gmail.com"], "interview_date": "2030-01-10",
                                                              "interview_time": "10:00", "duration_minutes": 45})
check("interview invite without Google Calendar gives a clear setup message", r.status_code == 409 and "Calendar" in r.json()["detail"], r.json()["detail"][:80])

legacy = requests.post(f"{API}/cases", files={"jd": JDS[4], "resume": ("be_a.docx", RESUMES["be_a.docx"])})
check("original one-off JD + resume endpoint still works", legacy.status_code == 200 and legacy.json()["job_id"] is None)

passed = sum(ok for _, ok in results)
print(f"\n{passed}/{len(results)} checks passed")
sys.exit(0 if passed == len(results) else 1)
