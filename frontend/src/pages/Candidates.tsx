import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, type CaseSummary, type Suitability } from "../api";
import { JobFilterSelect, matchesJobFilter, useJobs } from "../components/jobs";
import {
  ErrorBox, ExperienceBadge, SUITABILITY, ScoreBar, StageBadge, SuitabilityBadge, candidateLabel, formatDate, initials, scoreTone,
} from "../components/ui";

export default function Candidates() {
  const [cases, setCases] = useState<CaseSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const { selected } = useJobs();
  const [job, setJob] = useState(selected ? String(selected) : "all");
  const [band, setBand] = useState<"all" | Suitability>("all");
  const [showClosed, setShowClosed] = useState(false);

  useEffect(() => {
    api.listCases().then(setCases).catch((e) => setError(e.message));
  }, []);

  const closedCount = (cases ?? []).filter((c) => c.closed_at).length;
  const visible = (cases ?? [])
    .filter((c) => !!c.closed_at === showClosed)
    .filter((c) => matchesJobFilter(c, job))
    .filter((c) => band === "all" || c.suitability === band)
    .filter((c) => {
      const q = search.trim().toLowerCase();
      return !q || [c.candidate_name, c.candidate_email, c.resume_filename, c.job_title].some((v) => v?.toLowerCase().includes(q));
    })
    .sort((a, b) => b.semantic_score - a.semantic_score);

  return (
    <>
      <header className="page-head">
        <div>
          <h1>Candidate reports</h1>
          <p className="muted">Every evaluated candidate, best match first. Open a report for the evidence behind each score.</p>
        </div>
        <Link to="/new" className="btn btn-primary">+ New evaluation</Link>
      </header>
      <ErrorBox message={error} />

      <div className="segmented closed-toggle" role="group" aria-label="Candidatures">
        <button className={!showClosed ? "active" : ""} aria-pressed={!showClosed} onClick={() => setShowClosed(false)}>
          Active ({(cases?.length ?? 0) - closedCount})
        </button>
        <button className={showClosed ? "active" : ""} aria-pressed={showClosed} onClick={() => setShowClosed(true)}>
          Closed candidatures ({closedCount})
        </button>
      </div>

      <section className="card filters">
        <label>Search
          <input className="input" placeholder="Name, email or job" value={search} onChange={(e) => setSearch(e.target.value)} />
        </label>
        <label>Job position
          <JobFilterSelect value={job} onChange={setJob} />
        </label>
        <label>Suitability
          <select className="input" value={band} onChange={(e) => setBand(e.target.value as "all" | Suitability)}>
            <option value="all">All</option>
            {(Object.keys(SUITABILITY) as Suitability[]).map((s) => <option key={s} value={s}>{SUITABILITY[s].label}</option>)}
          </select>
        </label>
      </section>

      {cases === null ? (
        <p className="muted">Loading…</p>
      ) : visible.length === 0 ? (
        <section className="card empty">
          <p>{showClosed ? "No closed candidatures yet." : cases.length ? "No candidates match these filters." : "No candidates yet."}</p>
          {!cases.length && <Link to="/new" className="btn btn-primary">Upload JD & Resume</Link>}
        </section>
      ) : (
        <div className="report-grid">
          {visible.map((c) => (
            <Link key={c.id} to={`/cases/${c.id}`} className="card report-card">
              <div className="report-head">
                <span className="avatar" aria-hidden="true">{initials(candidateLabel(c))}</span>
                <span className="grow">
                  <b>{candidateLabel(c)}</b>
                  <small className="muted block">{c.job_title ?? c.jd_filename}</small>
                </span>
                <b className={`score big-score score-${scoreTone(c.semantic_score)}`}>{c.semantic_score.toFixed(0)}%</b>
              </div>
              <div className="badges"><SuitabilityBadge value={c.suitability} /><StageBadge stage={c.stage} /><ExperienceBadge status={c.experience_status} /></div>
              <ScoreBar label="Skills" value={c.scores.skills} />
              <ScoreBar label="Experience" value={c.scores.experience} />
              <ScoreBar label="Education" value={c.scores.education} />
              <small className="muted">
                {c.matched_jd} of {c.total_jd} JD lines matched{c.closed_at && ` · Closed ${formatDate(c.closed_at)}`}
              </small>
            </Link>
          ))}
        </div>
      )}
    </>
  );
}
