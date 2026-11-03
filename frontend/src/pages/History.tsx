import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, type CaseSummary } from "../api";
import { JobFilterSelect, matchesJobFilter, useJobs } from "../components/jobs";
import { ErrorBox, StageBadge, SuitabilityBadge, candidateLabel, formatDate, pct, scoreTone } from "../components/ui";

export default function History() {
  const [cases, setCases] = useState<CaseSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { selected } = useJobs();
  const [job, setJob] = useState(selected ? String(selected) : "all");
  const [status, setStatus] = useState("all");
  const navigate = useNavigate();

  useEffect(() => {
    api.listCases().then(setCases).catch((e) => setError(e.message));
  }, []);

  const visible = (cases ?? [])
    .filter((c) => matchesJobFilter(c, job))
    .filter((c) => status === "all" || (status === "open" ? !c.stage.startsWith("CLOSED_") : c.stage.startsWith("CLOSED_")));

  return (
    <>
      <header className="page-head">
        <div>
          <h1>Evaluation history</h1>
          <p className="muted">All JD–resume evaluations, most recently updated first.</p>
        </div>
      </header>
      <ErrorBox message={error} />

      <section className="card">
        <div className="card-head">
          <h2>{visible.length} evaluation{visible.length === 1 ? "" : "s"}</h2>
          <div className="row">
            <label className="sr-only" htmlFor="h-job">Job position</label>
            <JobFilterSelect id="h-job" className="input select" value={job} onChange={setJob} />
            <div className="segmented" role="group" aria-label="Status">
              {["all", "open", "closed"].map((f) => (
                <button key={f} className={status === f ? "active" : ""} aria-pressed={status === f} onClick={() => setStatus(f)}>{f}</button>
              ))}
            </div>
          </div>
        </div>
        {cases === null ? (
          <p className="muted">Loading…</p>
        ) : visible.length === 0 ? (
          <div className="empty"><p>No evaluations here yet.</p><Link to="/new" className="btn btn-primary">Upload JD & Resume</Link></div>
        ) : (
          <div className="table-wrap">
            <table className="table clickable">
              <thead>
                <tr>
                  <th>Evaluated</th><th>Candidate</th><th>Job title</th><th>Overall</th>
                  <th>Skills</th><th>Experience</th><th>Education</th><th>Status</th>
                </tr>
              </thead>
              <tbody>
                {visible.map((c) => (
                  <tr key={c.id} onClick={() => navigate(`/cases/${c.id}`)}>
                    <td><small>{formatDate(c.created_at)}</small></td>
                    <td>
                      <Link to={`/cases/${c.id}`} onClick={(e) => e.stopPropagation()}><b>{candidateLabel(c)}</b></Link>
                      <small className="muted block">{c.candidate_email ?? "email not found"}</small>
                    </td>
                    <td>{c.job_title ?? c.jd_filename}</td>
                    <td><span className={`score score-${scoreTone(c.semantic_score)}`}>{c.semantic_score.toFixed(1)}%</span>
                      <small className="muted"> {c.matched_jd}/{c.total_jd}</small></td>
                    <td>{pct(c.scores.skills)}</td>
                    <td>{pct(c.scores.experience)}</td>
                    <td>{pct(c.scores.education)}</td>
                    <td><div className="badges"><SuitabilityBadge value={c.suitability} /><StageBadge stage={c.stage} /></div></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
