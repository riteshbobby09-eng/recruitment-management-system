import { useCallback, useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeft, CalendarPlus, Sparkles } from "lucide-react";
import { api, type Case, type CaseSummary, type SettingsStatus } from "../api";
import { ErrorBox, StageStepper } from "../components/ui";
import ReportTab from "../components/ReportTab";
import InterviewTab from "../components/InterviewTab";
import HistoryTab from "../components/HistoryTab";
import AskAIDrawer from "../components/AskAIDrawer";

export default function CaseDetail({ status }: { status: SettingsStatus | null }) {
  const { id = "" } = useParams();
  const [params, setParams] = useSearchParams();
  const [item, setItem] = useState<Case | null>(null);
  const [similar, setSimilar] = useState<CaseSummary[]>([]);
  const [error, setError] = useState<string | null>(null);
  // The evaluation is the main view; interview rounds live only in the "Send interview" view.
  const [interviewOpen, setInterviewOpen] = useState(false);
  const initialQuestion = params.get("ask") ?? undefined;
  const [askOpen, setAskOpen] = useState(!!initialQuestion);

  useEffect(() => {
    setItem(null);
    setError(null);
    // "?view=interview" (from the homepage snapshot) opens the interview record directly.
    setInterviewOpen(params.get("view") === "interview");
    Promise.all([api.getCase(id), api.listCases()])
      .then(([c, all]) => {
        setItem(c);
        setSimilar(all.filter((s) => s.jd_doc_id === c.jd_doc_id && s.id !== c.id).sort((a, b) => b.semantic_score - a.semantic_score));
      })
      .catch((e) => setError(e.message));
  }, [id]);

  const closeAsk = useCallback(() => {
    setAskOpen(false);
    if (params.has("ask")) setParams({}, { replace: true });
  }, [params, setParams]);

  if (error) return <ErrorBox message={error} />;
  if (!item) return <p className="muted">Loading…</p>;

  const lastFeedback = [...item.history].reverse().find((h) => h.type === "feedback");

  return (
    <>
      <header className="page-head">
        <div>
          <Link to="/candidates" className="muted small">← Candidate reports</Link>
          <h1>{item.candidate_name ?? item.resume_filename}</h1>
          <p className="muted">Job: {item.metadata.job_title ?? item.jd_filename}{item.job_id ? ` · Job Position ${item.job_id}` : ""}</p>
        </div>
        <div className="row">
          <button className="btn" onClick={() => setAskOpen(true)}><Sparkles size={16} aria-hidden="true" /> Ask AI</button>
          {interviewOpen ? (
            <button className="btn" onClick={() => setInterviewOpen(false)}><ArrowLeft size={16} aria-hidden="true" /> Back to evaluation</button>
          ) : (
            <button className="btn btn-primary" onClick={() => setInterviewOpen(true)}>
              <CalendarPlus size={16} aria-hidden="true" /> Send Interview Invite
              {item.pending_invite && <span className="pill">1</span>}
            </button>
          )}
        </div>
      </header>

      {interviewOpen ? (
        <div className="stack">
          <section className="card">
            <h2>Interview stages</h2>
            <StageStepper stage={item.stage} closedAt={lastFeedback?.stage} candidatureClosedAt={item.candidature_closed?.at} />
          </section>
          <InterviewTab item={item} onChange={setItem} calendarConnected={!!status?.calendar.connected} timezone={status?.timezone ?? "Asia/Kolkata"} />
          <HistoryTab item={item} />
        </div>
      ) : (
        <ReportTab item={item} similar={similar} />
      )}

      <AskAIDrawer item={item} llmReady={!!status?.llm.key_present} open={askOpen} initialQuestion={initialQuestion} onClose={closeAsk} />
    </>
  );
}
