import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api, type Case } from "../api";
import { jobLabel, useJobs } from "../components/jobs";
import { ConfirmButton, ErrorBox, formatDate, scoreTone } from "../components/ui";

const ACCEPT = ".pdf,.docx";

interface Result { file: string; item?: Case; error?: string }

export default function NewAnalysis({ modelsLoaded }: { modelsLoaded: boolean }) {
  const { jobs, selected, select, reload } = useJobs();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const slot = Number(params.get("job")) || selected || 1;
  const job = jobs?.find((j) => j.slot === slot) ?? null;

  const [jdFile, setJdFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [savingJd, setSavingJd] = useState(false);
  const [resumes, setResumes] = useState<File[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [results, setResults] = useState<Result[]>([]);

  // Arriving with ?job=N (from a dashboard card) makes that opening the selected one.
  useEffect(() => { if (slot !== selected) select(slot); }, [slot]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { setJdFile(null); setTitle(""); setResumes([]); setResults([]); setError(null); }, [slot]);

  async function saveJd() {
    if (!jdFile || !job) return;
    const replacing = !!job.jd;
    setSavingJd(true);
    setError(null);
    try {
      await api.uploadJobJd(job.slot, jdFile, title, replacing);
      setJdFile(null);
      setTitle("");
      reload();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSavingJd(false);
    }
  }

  async function evaluate(event: React.FormEvent) {
    event.preventDefault();
    if (!job?.jd || !resumes.length) return;
    setBusy(true);
    setError(null);
    setResults([]);
    // One resume at a time: each result shows as soon as it is ready.
    const done: Result[] = [];
    for (const resume of resumes) {
      try {
        done.push({ file: resume.name, item: await api.evaluateForJob(job.slot, resume) });
      } catch (e) {
        done.push({ file: resume.name, error: (e as Error).message });
      }
      setResults([...done]);
    }
    setBusy(false);
    setResumes([]);
    reload();
    if (done.length === 1 && done[0].item) navigate(`/cases/${done[0].item.id}`);
  }

  return (
    <>
      <header className="page-head">
        <div>
          <h1>Upload JD & Resume</h1>
          <p className="muted">Each job position keeps one active JD. Every resume is evaluated against the selected position's JD.</p>
        </div>
      </header>

      <div className="segmented job-tabs" role="tablist" aria-label="Job position">
        {(jobs ?? [1, 2, 3, 4].map((s) => ({ slot: s, title: null }))).map((j) => (
          <button key={j.slot} role="tab" aria-selected={j.slot === slot} className={j.slot === slot ? "active" : ""}
            onClick={() => navigate(`/new?job=${j.slot}`)}>
            {jobLabel(j)}
          </button>
        ))}
      </div>
      <ErrorBox message={error} />

      <section className="card">
        <div className="card-head">
          <h2>{job ? jobLabel(job) : `Job Position ${slot}`}</h2>
          <span className={`badge badge-${job?.jd ? "good" : "warn"}`}>{job?.jd ? "Active JD" : "No JD yet"}</span>
        </div>
        {job?.jd ? (
          <p className="muted">
            Active JD: <b>{job.jd.filename}</b> · uploaded {formatDate(job.jd.uploaded_at)} · {job.candidates_current_jd} candidate{job.candidates_current_jd === 1 ? "" : "s"} evaluated against it
            {job.previous_jds.length > 0 && ` · ${job.previous_jds.length} earlier JD${job.previous_jds.length === 1 ? "" : "s"} replaced`}
          </p>
        ) : (
          <p className="muted">Upload the JD for this position once; then add as many resumes as you like.</p>
        )}
        <div className="jd-upload">
          <DropZone label={job?.jd ? "Replace JD (optional)" : "Job description"} files={jdFile ? [jdFile] : []} onFiles={(f) => setJdFile(f[0] ?? null)} />
          <label className="stack-label">Job title (optional — read from the JD if empty)
            <input className="input" value={title} maxLength={120} onChange={(e) => setTitle(e.target.value)} placeholder={job?.title ?? "e.g. Senior Network Engineer"} />
          </label>
          {job?.jd ? (
            <ConfirmButton className="btn" disabled={!jdFile || savingJd} label={savingJd ? "Saving JD…" : "Replace JD"}
              confirmLabel="Yes, replace JD" onConfirm={saveJd}
              message={`Replace the active JD (${job.jd.filename}) with ${jdFile?.name ?? "the new file"}? New resumes will be evaluated against the new JD; earlier candidates keep their records.`} />
          ) : (
            <button type="button" className="btn" disabled={!jdFile || savingJd} onClick={saveJd}>{savingJd ? "Saving JD…" : "Save JD"}</button>
          )}
        </div>
      </section>

      <form className="card" onSubmit={evaluate}>
        <h2>Evaluate resumes</h2>
        {!job?.jd && <div className="alert alert-warn">Save a JD for this position before adding resumes.</div>}
        <DropZone label="Candidate resumes" multiple files={resumes} onFiles={setResumes} />
        <div className="upload-actions">
          {!modelsLoaded && <div className="alert alert-warn">Models are still loading. The first start downloads them (~550 MB); analysis will wait for them.</div>}
          <button className="btn btn-primary" disabled={!job?.jd || !resumes.length || busy}>
            {busy
              ? `Analysing ${Math.min(results.length + 1, resumes.length)} of ${resumes.length}…`
              : `Evaluate against ${job?.title ?? "this JD"}${resumes.length > 1 ? ` (${resumes.length} resumes)` : ""}`}
          </button>
          <p className="muted small">
            Each JD requirement is checked against the resume for matching evidence. The match score supports your review; it is not a hiring decision.
          </p>
        </div>
      </form>

      {results.length > 0 && (
        <section className="card">
          <h2>Results for {job ? jobLabel(job) : ""}</h2>
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>Resume</th><th>Candidate</th><th>Match score</th><th></th></tr></thead>
              <tbody>
                {results.map((r) => (
                  <tr key={r.file}>
                    <td>{r.file}</td>
                    {r.item ? (
                      <>
                        <td>{r.item.candidate_name ?? "Name not found"}</td>
                        <td><span className={`score score-${scoreTone(r.item.report.semantic_score)}`}>{r.item.report.semantic_score.toFixed(1)}%</span></td>
                        <td><Link to={`/cases/${r.item.id}`}>Open report →</Link></td>
                      </>
                    ) : (
                      <td colSpan={3}><span className="text-bad">{r.error}</span></td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </>
  );
}

function DropZone({ label, files, onFiles, multiple = false }: {
  label: string; files: File[]; onFiles: (f: File[]) => void; multiple?: boolean;
}) {
  const [over, setOver] = useState(false);
  const pick = (list: FileList | null) => onFiles(Array.from(list ?? []).slice(0, multiple ? undefined : 1));
  return (
    <label
      className={`dropzone ${over ? "over" : ""} ${files.length ? "filled" : ""}`}
      onDragOver={(e) => { e.preventDefault(); setOver(true); }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); pick(e.dataTransfer.files); }}
    >
      <input type="file" accept={ACCEPT} multiple={multiple} onChange={(e) => pick(e.target.files)} />
      <b>{label}</b>
      {files.length === 0 ? (
        <span className="muted">{multiple ? "Drop one or more files here or click to choose" : "Drop a file here or click to choose"}</span>
      ) : (
        <span className="muted">{files.length === 1 ? files[0].name : `${files.length} files: ${files.map((f) => f.name).join(", ")}`}</span>
      )}
    </label>
  );
}
