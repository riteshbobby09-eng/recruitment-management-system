import { useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, CheckCircle2 } from "lucide-react";
import type { Case, CaseSummary, Match } from "../api";
import { ExperienceBadge, PipelineMini, ScoreBar, ScoreRing, SuitabilityBadge, candidateLabel, initials, scoreTone } from "./ui";

// Evidence pairs shown per section; the full matching stays in the backend report.
const ROWS_PER_SECTION = 3;

const SECTION_LABEL: Record<string, string> = {
  skills: "Skills",
  work_experience: "Work experience",
  education_qualification: "Education",
  other: "Other requirements",
};
const SECTION_ORDER = Object.keys(SECTION_LABEL);

type View = "summary" | "matched" | "unmatched" | "skills" | "experience" | "education" | "certifications";

// Each section view picks JD lines by their scoring section, or (certifications) by the heading they sat under.
const SECTION_VIEWS: { view: View; label: string; pick: (m: Match) => boolean }[] = [
  { view: "skills", label: "Skills", pick: (m) => m.jd_scoring_section === "skills" },
  { view: "experience", label: "Work experience", pick: (m) => m.jd_scoring_section === "work_experience" },
  { view: "education", label: "Education", pick: (m) => m.jd_scoring_section === "education_qualification" },
  { view: "certifications", label: "Certifications", pick: (m) => m.jd_section === "certifications" },
];

const NEXT_STEP: Record<string, string> = {
  STRONG: "Most JD requirements have resume evidence. A good candidate to send an interview.",
  GOOD: "Solid coverage with a few gaps. Review the unmatched sections before sending an interview.",
  PARTIAL: "Partial coverage. Check the unmatched sections, or ask AI about them, before deciding.",
  WEAK: "Few JD requirements have resume evidence. Review carefully before moving forward.",
};

/** Matched lines first, strongest first, then the gaps. */
function topRows(matches: Match[]) {
  return [...matches]
    .sort((a, b) => Number(b.semantic_match) - Number(a.semantic_match) || b.similarity_score - a.similarity_score)
    .slice(0, ROWS_PER_SECTION);
}

function bySection(matches: Match[]) {
  return SECTION_ORDER.map((key) => ({ key, label: SECTION_LABEL[key], rows: matches.filter((m) => m.jd_scoring_section === key) }))
    .filter((s) => s.rows.length);
}

export default function ReportTab({ item, similar }: { item: Case; similar: CaseSummary[] }) {
  const [view, setView] = useState<View>("summary");
  const { report, matches } = item;
  const matched = matches.filter((m) => m.semantic_match);
  const unmatched = matches.filter((m) => !m.semantic_match);

  const navItems: { view: View; label: string; count?: number }[] = [
    { view: "matched", label: "Matched sections", count: matched.length },
    { view: "unmatched", label: "Unmatched sections", count: unmatched.length },
    { view: "summary", label: "Final summary" },
    ...SECTION_VIEWS.map((s) => ({ view: s.view, label: s.label, count: matches.filter(s.pick).length })),
  ];

  return (
    <div className="eval-layout">
      <nav className="eval-nav" aria-label="Evaluation sections">
        <button className={`score-button ${view === "summary" ? "active" : ""}`} onClick={() => setView("summary")}>
          <span className="muted small">Match score</span>
          <b className={`score score-${scoreTone(report.scores.overall)}`}>{report.scores.overall.toFixed(1)}%</b>
          <SuitabilityBadge value={report.suitability} />
        </button>
        {navItems.map((n) => (
          <button key={n.view} className={view === n.view ? "active" : ""} aria-current={view === n.view ? "page" : undefined} onClick={() => setView(n.view)}>
            {n.label}
            {n.count !== undefined && <span className="nav-count">{n.count}</span>}
          </button>
        ))}
      </nav>

      <div className="eval-main">
        {view === "summary" && <FinalSummary item={item} similar={similar} />}
        {view === "matched" && (
          <EvidencePanel title="Matched sections" note="Top resume evidence for the JD requirements it covers."
            empty="No JD requirement has matching resume evidence."
            groups={bySection(matched).map((g) => ({ ...g, rows: topRows(g.rows) }))} />
        )}
        {view === "unmatched" && (
          <EvidencePanel title="Unmatched sections" note="JD requirements with no matching resume line. Probe these in the interview."
            empty="Every JD requirement has matching resume evidence."
            groups={bySection(unmatched).map((g) => ({ ...g, rows: topRows(g.rows) }))} />
        )}
        {SECTION_VIEWS.filter((s) => s.view === view).map((s) => {
          const rows = matches.filter(s.pick);
          return (
            <EvidencePanel key={s.view} title={s.label}
              empty={`This JD has no ${s.label.toLowerCase()} requirements, so there is nothing to match in this section.`}
              note={`${rows.filter((m) => m.semantic_match).length} of ${rows.length} requirements matched.`}
              groups={rows.length ? [{ key: s.view, label: "", rows: topRows(rows) }] : []} />
          );
        })}
      </div>
    </div>
  );
}

function FinalSummary({ item, similar }: { item: Case; similar: CaseSummary[] }) {
  const { report, metadata } = item;
  return (
    <div className="stack">
      <section className="card">
        <div className="card-head">
          <h2>Final summary</h2>
          <SuitabilityBadge value={report.suitability} />
        </div>
        <div className="summary-grid">
          <div className="ring-wrap">
            <ScoreRing score={report.scores.overall} suitability={report.suitability} />
            <small className="muted">{report.matched_jd} of {report.total_jd} JD requirements matched</small>
          </div>
          <div className="score-bars">
            <ScoreBar label="Skills" value={report.scores.skills} />
            <ScoreBar label="Experience" value={report.scores.experience} />
            <ScoreBar label="Education" value={report.scores.education} />
          </div>
          <PipelineMini stage={item.stage} candidatureClosedAt={item.candidature_closed?.at}
            closedAt={[...item.history].reverse().find((h) => h.type === "feedback")?.stage} />
        </div>
        <p className="note">{NEXT_STEP[report.suitability]} Based on the score bands only; you decide.</p>
        <div className="facts-row">
          <span>{metadata.candidate_email ?? "Email not found"}</span>
          <span>{metadata.candidate_experience ?? "?"} yrs experience · JD asks {metadata.jd_min_experience ?? "?"}+</span>
          <ExperienceBadge status={metadata.experience_status} />
        </div>
      </section>

      <div className="grid-2">
        <section className="card">
          <h2>Key strengths</h2>
          {report.top_evidence.length === 0 ? <p className="muted">No JD requirement was matched.</p> : (
            <ul className="plain why">
              {report.top_evidence.slice(0, 3).map((e) => (
                <li key={e.resume_line}><CheckCircle2 size={16} className="text-good" aria-hidden="true" /><span>{e.resume_text}</span></li>
              ))}
            </ul>
          )}
        </section>
        <section className="card">
          <h2>Key gaps</h2>
          {report.missing_requirements.length === 0 ? <p className="muted">Every JD requirement has resume evidence.</p> : (
            <ul className="plain why">
              {report.missing_requirements.slice(0, 3).map((m) => (
                <li key={m.jd_line}><AlertTriangle size={16} className="text-warn" aria-hidden="true" /><span>{m.jd_text}</span></li>
              ))}
            </ul>
          )}
        </section>
      </div>

      {similar.length > 0 && (
        <section className="card">
          <h2>Other candidates for this JD</h2>
          <ul className="plain similar">
            {similar.slice(0, 5).map((c) => (
              <li key={c.id}>
                <span className="avatar small" aria-hidden="true">{initials(candidateLabel(c))}</span>
                <Link to={`/cases/${c.id}`} className="grow">{candidateLabel(c)}</Link>
                <b className={`score score-${scoreTone(c.semantic_score)}`}>{c.semantic_score.toFixed(0)}%</b>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

interface Group { key: string; label: string; rows: Match[] }

function EvidencePanel({ title, note, groups, empty }: { title: string; note: string; groups: Group[]; empty: string }) {
  return (
    <section className="card">
      <h2>{title}</h2>
      <p className="muted small">{note}</p>
      {groups.length === 0 ? (
        <p className="muted">{empty}</p>
      ) : groups.map((g) => (
        <div key={g.key} className="ev-group">
          {g.label && <h3 className="eyebrow">{g.label}</h3>}
          <div className="ev-grid ev-grid-head" aria-hidden="true"><span>JD requirement</span><span>Resume evidence</span></div>
          {g.rows.map((m) => (
            <div key={m.jd_line} className={`ev-grid ${m.semantic_match ? "" : "ev-missing"}`}>
              <div className="ev-cell ev-jd"><span className="sr-only">JD requirement: </span>{m.jd_text}</div>
              {/* The resume line the backend matched to this JD line; below the threshold it is not shown as evidence. */}
              <div className="ev-cell ev-resume">
                <span className="sr-only">Resume evidence: </span>
                {m.semantic_match ? m.resume_text : (
                  <>
                    <span className="badge badge-warn ev-below">Below threshold — closest resume line</span>
                    <span className="ev-closest">{m.resume_text}</span>
                  </>
                )}
              </div>
            </div>
          ))}
        </div>
      ))}
    </section>
  );
}
