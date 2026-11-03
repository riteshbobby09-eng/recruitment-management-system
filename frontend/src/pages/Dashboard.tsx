import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  Bar, BarChart, CartesianGrid, Cell, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { AlertTriangle, CalendarClock, ClipboardCheck, Gauge, Sparkles, Star, Users } from "lucide-react";
import { api, type Analytics, type CaseSummary, type JobOpening, type Stage, type Suitability } from "../api";
import { jobLabel, useJobs } from "../components/jobs";
import {
  ErrorBox, SUITABILITY, StageBadge, SuitabilityBadge, candidateLabel, formatDate, pct, roundLabel, scoreTone,
} from "../components/ui";

const RANGES = [7, 30, 90];
const REFRESH_MS = 30_000;
const COLORS = { primary: "#2f5bea", good: "#1a7f4b", warn: "#d18a00", bad: "#c0392b", info: "#1f6fb2", grid: "#eef0f3" };
const INTERVIEW_STAGES: Stage[] = ["L1_SCHEDULED", "READY_L2", "L2_SCHEDULED", "READY_HR", "HR_SCHEDULED"];
const ASK_SUGGESTIONS = [
  "Which JD requirements are not covered by the resume?",
  "Does the candidate have hands-on experience with the core skills?",
  "Summarise the candidate's relevant experience.",
];

export default function Dashboard() {
  const [days, setDays] = useState(30);
  const [data, setData] = useState<Analytics | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { jobs, selected, select, reload: reloadJobs } = useJobs();

  // Re-read the database on an interval and when the recruiter returns to the tab,
  // so the interview snapshot follows stage changes made in the Send Interview Invite workflow.
  useEffect(() => {
    const load = () => {
      reloadJobs();
      api.analytics(days, selected).then((d) => { setData(d); setError(null); }).catch((e) => setError(e.message));
    };
    load();
    const timer = window.setInterval(load, REFRESH_MS);
    const onVisible = () => document.visibilityState === "visible" && load();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [days, selected, reloadJobs]);

  if (error) return <ErrorBox message={error} />;
  if (!data) return <p className="muted">Loading dashboard…</p>;

  const { kpis } = data;
  const selectedJob = jobs?.find((j) => j.slot === selected);
  return (
    <>
      <header className="page-head">
        <div>
          <span className="muted small">Welcome back</span>
          <h1>Recruitment dashboard</h1>
          <p className="muted small">Showing: {selectedJob ? jobLabel(selectedJob) : "all job positions"}</p>
        </div>
        <div className="row">
          <label className="sr-only" htmlFor="range">Trend period</label>
          <select id="range" className="input select" value={days} onChange={(e) => setDays(Number(e.target.value))}>
            {RANGES.map((d) => <option key={d} value={d}>Last {d} days</option>)}
          </select>
          <Link to={`/new${selected ? `?job=${selected}` : ""}`} className="btn btn-primary">+ New evaluation</Link>
        </div>
      </header>

      <JobOpeningsRow jobs={jobs} selected={selected} onSelect={select} />

      {kpis.evaluations === 0 ? (
        <section className="card empty">
          <h2>No evaluations {selectedJob ? "for this position " : ""}yet</h2>
          <p className="muted">
            {selectedJob?.jd ? "Add resumes for this position to see match scores, evidence and analytics here."
              : "Upload a job description and resumes to see match scores, evidence and analytics here."}
          </p>
          <Link to={`/new${selected ? `?job=${selected}` : ""}`} className="btn btn-primary">Upload JD & Resume</Link>
        </section>
      ) : (
        <div className="stack">
          <section className="kpi-grid" aria-label="Key figures">
            <KpiCard icon={<Users size={18} />} label="Evaluations" value={String(kpis.evaluations)}
              note={`${kpis.jobs} job${kpis.jobs === 1 ? "" : "s"}`} spark={data.trend.points.map((p) => p.evaluations)} />
            <KpiCard icon={<Gauge size={18} />} label="Avg. match score" value={pct(kpis.avg_score, 1)}
              note={`Skills ${pct(kpis.avg_skills)} · Exp ${pct(kpis.avg_experience)} · Edu ${pct(kpis.avg_education)}`}
              spark={data.trend.points.map((p) => p.avg_score ?? 0)} />
            <KpiCard icon={<Star size={18} />} label="Strong matches" value={String(kpis.strong_matches)}
              note={`${pct((100 * kpis.strong_matches) / kpis.evaluations)} of evaluations`} />
            <KpiCard icon={<CalendarClock size={18} />} label="In interviews" value={String(kpis.in_interviews)}
              note={`${kpis.selected} selected · ${kpis.rejected} rejected`} />
            <KpiCard icon={<ClipboardCheck size={18} />} label="Invites awaiting approval" value={String(kpis.awaiting_approval)}
              note="Drafts waiting for your decision" tone={kpis.awaiting_approval ? "warn" : undefined} />
          </section>

          <div className="dash-grid-2">
            <PipelineCard data={data} />
            <InterviewPipelineCard data={data} />
          </div>

          <div className="dash-grid-2">
            <SuitabilityCard data={data} />
            <AskAICard candidates={data.recent} />
          </div>

          <div className="dash-grid-2">
            <TrendCard data={data} />
            <JobsCard data={data} />
          </div>

          <div className="dash-grid-2 wide-right">
            <BreakdownCard data={data} />
            <RecentCard items={data.recent} />
          </div>
        </div>
      )}
    </>
  );
}

/** The four job openings; selecting one scopes the whole dashboard to it. */
function JobOpeningsRow({ jobs, selected, onSelect }: {
  jobs: JobOpening[] | null; selected: number | null; onSelect: (slot: number | null) => void;
}) {
  if (!jobs) return null;
  return (
    <section aria-label="Job positions" className="jobs-section">
      <div className="card-head">
        <h2>Job positions</h2>
        <button className={`chip ${selected === null ? "chip-active" : ""}`} aria-pressed={selected === null} onClick={() => onSelect(null)}>
          All positions
        </button>
      </div>
      <div className="job-grid">
        {jobs.map((j) => (
          <div key={j.slot} className={`card job-card job-slot-${j.slot} ${j.jd ? "" : "job-empty"} ${selected === j.slot ? "selected" : ""}`}>
            <button className="job-select" aria-pressed={selected === j.slot} onClick={() => onSelect(j.slot)}>
              <span className="muted small">Job Position {j.slot}</span>
              <b className="job-title">{j.title ?? "Empty slot"}</b>
              <span className={`badge badge-${j.jd ? "good" : "warn"}`}>{j.jd ? "Active JD" : "No JD"}</span>
              <small className="muted truncate" title={j.jd?.filename}>{j.jd ? j.jd.filename : "Upload a JD to start"}</small>
              <small className="muted">{j.candidates} candidate{j.candidates === 1 ? "" : "s"} evaluated</small>
            </button>
            <Link to={`/new?job=${j.slot}`} className="btn job-action">{j.jd ? "Evaluate resumes" : "Upload JD"}</Link>
          </div>
        ))}
      </div>
    </section>
  );
}

function KpiCard({ icon, label, value, note, spark, tone }: {
  icon: React.ReactNode; label: string; value: string; note: string; spark?: number[]; tone?: string;
}) {
  const points = spark?.map((v, i) => ({ i, v }));
  return (
    <div className="card kpi-card">
      <div className="kpi-top">
        <span className="kpi-icon" aria-hidden="true">{icon}</span>
        {points && points.some((p) => p.v > 0) && (
          <div className="spark" aria-hidden="true">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={points.slice(-14)} margin={{ top: 0, right: 0, bottom: 0, left: 0 }}>
                <Bar dataKey="v" fill={COLORS.primary} radius={[2, 2, 0, 0]} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>
      <b className={`kpi-value ${tone ? `text-${tone}` : ""}`}>{value}</b>
      <span className="kpi-label">{label}</span>
      <small className="muted">{note}</small>
    </div>
  );
}

function PipelineCard({ data }: { data: Analytics }) {
  const s = data.stages;
  const groups = [
    { label: "Ready for Round 1", count: s.READY_L1 ?? 0, color: COLORS.info },
    { label: "In interviews", count: INTERVIEW_STAGES.reduce((n, st) => n + (s[st] ?? 0), 0), color: COLORS.primary },
    { label: "Selected", count: s.CLOSED_SELECTED ?? 0, color: COLORS.good },
    { label: "Rejected", count: s.CLOSED_REJECTED ?? 0, color: COLORS.bad },
  ];
  const total = data.kpis.evaluations;
  return (
    <section className="card">
      <h2>Pipeline health</h2>
      <p className="muted small">{total} candidate{total === 1 ? "" : "s"} evaluated</p>
      <div className="stacked" role="img" aria-label={groups.map((g) => `${g.label} ${g.count}`).join(", ")}>
        {groups.filter((g) => g.count).map((g) => (
          <span key={g.label} style={{ width: `${(100 * g.count) / total}%`, background: g.color }} />
        ))}
      </div>
      <div className="pipe-counts">
        {groups.map((g) => (
          <div key={g.label}><span className="legend-dot" style={{ background: g.color }} />{g.label}<b>{g.count}</b></div>
        ))}
      </div>
      <h3 className="eyebrow">Conversion flow</h3>
      <ul className="plain conversion">
        {data.conversion.map((c) => (
          <li key={c.to}>
            <span>{roundLabel(c.from)} <span className="muted">→ {roundLabel(c.to)}</span></span>
            <span className="conv-bar"><span style={{ width: `${c.rate ?? 0}%` }} /></span>
            <b>{c.rate === null ? "n/a" : `${c.rate}%`}</b>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Read-only: how many candidates are at each interview stage, and how far they have got. */
function InterviewPipelineCard({ data }: { data: Analytics }) {
  const s = data.stages;
  const total = data.kpis.evaluations;
  const decided = (s.CLOSED_SELECTED ?? 0) + (s.CLOSED_REJECTED ?? 0);
  const closed = data.kpis.closed_candidatures;
  const rows: { stage: string; parts: { label: string; count: number; color: string }[] }[] = [
    { stage: "Round 1 Technical", parts: [
      { label: "Ready", count: s.READY_L1 ?? 0, color: COLORS.warn },
      { label: "Scheduled", count: s.L1_SCHEDULED ?? 0, color: COLORS.primary },
    ] },
    { stage: "Round 2 Technical", parts: [
      { label: "Ready", count: s.READY_L2 ?? 0, color: COLORS.warn },
      { label: "Scheduled", count: s.L2_SCHEDULED ?? 0, color: COLORS.primary },
    ] },
    { stage: "HR Discussion", parts: [
      { label: "Ready", count: s.READY_HR ?? 0, color: COLORS.warn },
      { label: "Scheduled", count: s.HR_SCHEDULED ?? 0, color: COLORS.primary },
    ] },
    { stage: "Final Decision", parts: [
      { label: "Selected", count: s.CLOSED_SELECTED ?? 0, color: COLORS.good },
      { label: "Rejected", count: s.CLOSED_REJECTED ?? 0, color: COLORS.bad },
    ] },
    { stage: "Close Candidature", parts: [
      { label: "Closed", count: closed, color: "#5b6576" },
      { label: "Ready to close", count: decided - closed, color: "#aab2bf" },
    ] },
  ];
  return (
    <section className="card">
      <h2>Interview pipeline summary</h2>
      <p className="muted small">Candidates at each interview stage, out of {total} evaluated</p>
      <ul className="plain stage-progress">
        {rows.map((r) => {
          const count = r.parts.reduce((n, p) => n + p.count, 0);
          return (
            <li key={r.stage}>
              <div className="stage-progress-head"><b>{r.stage}</b><span className="muted small">{count} of {total}</span></div>
              <div className="stacked thin" role="img" aria-label={r.parts.map((p) => `${p.label} ${p.count}`).join(", ")}>
                {r.parts.filter((p) => p.count).map((p) => (
                  <span key={p.label} style={{ width: `${(100 * p.count) / total}%`, background: p.color }} />
                ))}
              </div>
              <div className="stage-progress-parts">
                {r.parts.map((p) => (
                  <span key={p.label}><span className="legend-dot" style={{ background: p.color }} />{p.label} <b>{p.count}</b></span>
                ))}
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function SuitabilityCard({ data }: { data: Analytics }) {
  const slices = (Object.keys(data.suitability) as Suitability[])
    .map((k) => ({ key: k, name: SUITABILITY[k].label, value: data.suitability[k], color: SUITABILITY[k].color }));
  return (
    <section className="card">
      <h2>Candidate suitability</h2>
      <p className="muted small">Bands on the overall match score: strong ≥ 75, good ≥ 60, partial ≥ 40</p>
      <div className="donut">
        <ResponsiveContainer width="100%" height={180}>
          <PieChart>
            <Pie data={slices.filter((s) => s.value)} dataKey="value" nameKey="name" innerRadius={52} outerRadius={80} paddingAngle={2}>
              {slices.filter((s) => s.value).map((s) => <Cell key={s.key} fill={s.color} />)}
            </Pie>
            <Tooltip />
          </PieChart>
        </ResponsiveContainer>
        <div className="donut-center"><b>{data.kpis.evaluations}</b><small className="muted">evaluated</small></div>
      </div>
      <ul className="plain legend">
        {slices.map((s) => (
          <li key={s.key}><span className="legend-dot" style={{ background: s.color }} />{s.name}<b>{s.value}</b></li>
        ))}
      </ul>
    </section>
  );
}

function AskAICard({ candidates }: { candidates: CaseSummary[] }) {
  const navigate = useNavigate();
  const [caseId, setCaseId] = useState(candidates[0]?.id ?? "");
  const [question, setQuestion] = useState("");
  const go = (q: string) => q.trim().length >= 3 && caseId && navigate(`/cases/${caseId}?ask=${encodeURIComponent(q.trim())}`);
  return (
    <section className="card ai-card">
      <div className="ai-head"><Sparkles size={18} aria-hidden="true" /><h2>Ask AI</h2></div>
      <p className="small">Answers cite the candidate's resume and JD lines. Powered by OpenRouter.</p>
      <label className="ai-label" htmlFor="ai-candidate">Candidate</label>
      <select id="ai-candidate" className="input" value={caseId} onChange={(e) => setCaseId(e.target.value)}>
        {candidates.map((c) => <option key={c.id} value={c.id}>{candidateLabel(c)} · {c.job_title ?? c.jd_filename}</option>)}
      </select>
      <span className="ai-label">Try asking</span>
      <div className="ai-suggestions">
        {ASK_SUGGESTIONS.map((s) => <button key={s} type="button" onClick={() => go(s)}>{s}</button>)}
      </div>
      <form className="ai-input" onSubmit={(e) => { e.preventDefault(); go(question); }}>
        <label className="sr-only" htmlFor="ai-question">Question</label>
        <input id="ai-question" className="input" placeholder="Ask about this candidate…" value={question}
          maxLength={500} onChange={(e) => setQuestion(e.target.value)} />
        <button className="btn" disabled={question.trim().length < 3}>Ask</button>
      </form>
    </section>
  );
}

// Evaluated resumes, then the candidates moved forward into each interview round.
const TREND_LINES = [
  { key: "evaluations", name: "Resumes evaluated", color: COLORS.primary },
  { key: "round1", name: "Moved to Round 1", color: "#d18a00" },
  { key: "round2", name: "Moved to Round 2", color: "#6d28d9" },
  { key: "hr", name: "Moved to HR", color: "#0f766e" },
  { key: "selected", name: "Selected", color: COLORS.good },
] as const;

function TrendCard({ data }: { data: Analytics }) {
  const points = data.trend.points.map((p) => ({ ...p, label: p.date.slice(5) }));
  const totals = TREND_LINES.map((l) => ({ ...l, total: points.reduce((n, p) => n + p[l.key], 0) }));
  return (
    <section className="card">
      <h2>Evaluation trend</h2>
      <p className="muted small">Resumes evaluated per day and candidates moved into interview rounds, last {data.trend.days} days</p>
      <ResponsiveContainer width="100%" height={250}>
        <LineChart data={points} margin={{ top: 8, right: 12, bottom: 0, left: -20 }}>
          <CartesianGrid stroke={COLORS.grid} vertical={false} />
          <XAxis dataKey="label" tick={{ fontSize: 11 }} interval="preserveStartEnd" minTickGap={24} />
          <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
          <Tooltip />
          {TREND_LINES.map((l) => (
            <Line key={l.key} type="monotone" dataKey={l.key} name={l.name} stroke={l.color} strokeWidth={2.5}
              dot={{ r: 3 }} activeDot={{ r: 5 }} isAnimationActive={false} />
          ))}
        </LineChart>
      </ResponsiveContainer>
      <ul className="plain trend-legend">
        {totals.map((t) => (
          <li key={t.key}><span className="legend-line" style={{ background: t.color }} />{t.name}<b>{t.total}</b></li>
        ))}
      </ul>
    </section>
  );
}

function JobsCard({ data }: { data: Analytics }) {
  return (
    <section className="card">
      <h2>Match quality per job</h2>
      <p className="muted small">Average overall match score of the candidates evaluated for each JD</p>
      <ul className="plain job-bars">
        {data.jobs.slice(0, 6).map((j) => (
          <li key={j.job_title}>
            <span className="truncate" title={j.job_title}>{j.job_title}<small className="muted"> · {j.candidates}</small></span>
            <span className="bar"><span className={`bar-fill fill-${scoreTone(j.avg_score)}`} style={{ width: `${j.avg_score}%` }} /></span>
            <b className={`score score-${scoreTone(j.avg_score)}`}>{j.avg_score.toFixed(0)}%</b>
          </li>
        ))}
      </ul>
      {data.top_missing.length > 0 && (
        <div className="missing-box">
          <h3><AlertTriangle size={15} aria-hidden="true" /> Top missing requirements</h3>
          <ul className="plain">
            {data.top_missing.map((m) => (
              <li key={m.requirement}><span>{m.requirement}</span><b>{m.share}%</b></li>
            ))}
          </ul>
          <small className="muted">Share of evaluated candidates whose resume had no line ≥ the similarity threshold.</small>
        </div>
      )}
    </section>
  );
}

function BreakdownCard({ data }: { data: Analytics }) {
  const k = data.kpis;
  const bars = [
    { name: "Overall", value: k.avg_score },
    { name: "Skills", value: k.avg_skills },
    { name: "Experience", value: k.avg_experience },
    { name: "Education", value: k.avg_education },
  ].filter((b) => b.value !== null);
  return (
    <section className="card">
      <h2>Average score breakdown</h2>
      <p className="muted small">Share of JD lines matched in each section, averaged over candidates</p>
      <ResponsiveContainer width="100%" height={220}>
        <BarChart data={bars} margin={{ top: 8, right: 8, bottom: 0, left: -16 }}>
          <CartesianGrid stroke={COLORS.grid} vertical={false} />
          <XAxis dataKey="name" tick={{ fontSize: 12 }} />
          <YAxis domain={[0, 100]} unit="%" tick={{ fontSize: 11 }} />
          <Tooltip formatter={(v: number) => `${v.toFixed(1)}%`} />
          <Bar dataKey="value" name="Avg. score" radius={[4, 4, 0, 0]}>
            {bars.map((b) => <Cell key={b.name} fill={b.name === "Overall" ? COLORS.primary : COLORS.info} />)}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </section>
  );
}

function RecentCard({ items }: { items: CaseSummary[] }) {
  const navigate = useNavigate();
  return (
    <section className="card">
      <div className="card-head">
        <h2>Recent activity</h2>
        <Link to="/history" className="small">View all →</Link>
      </div>
      <div className="table-wrap">
        <table className="table clickable">
          <thead>
            <tr><th>Candidate</th><th>Job title</th><th>Match</th><th>Status</th><th>Date</th></tr>
          </thead>
          <tbody>
            {items.map((c) => (
              <tr key={c.id} onClick={() => navigate(`/cases/${c.id}`)}>
                <td><Link to={`/cases/${c.id}`} onClick={(e) => e.stopPropagation()}><b>{candidateLabel(c)}</b></Link></td>
                <td>{c.job_title ?? c.jd_filename}</td>
                <td><span className={`score score-${scoreTone(c.semantic_score)}`}>{c.semantic_score.toFixed(1)}%</span></td>
                <td><div className="badges"><SuitabilityBadge value={c.suitability} /><StageBadge stage={c.stage} /></div></td>
                <td><small>{formatDate(c.updated_at)}</small></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
