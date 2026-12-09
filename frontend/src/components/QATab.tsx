import { useEffect, useRef, useState } from "react";
import { api, type Case, type Evidence, type QAResult } from "../api";
import { ErrorBox } from "./ui";

const SUGGESTIONS = [
  "Does the candidate have hands-on experience with the required core skills?",
  "Which JD requirements are not covered by the resume?",
  "What education or certifications does the candidate hold?",
];

interface Props {
  item: Case;
  llmReady: boolean;
  /** Asked once on open, e.g. a question typed on the dashboard. */
  initialQuestion?: string;
}

export default function QATab({ item, llmReady, initialQuestion }: Props) {
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<QAResult[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const askedInitial = useRef(false);

  useEffect(() => {
    if (initialQuestion && llmReady && !askedInitial.current) {
      askedInitial.current = true;
      ask(initialQuestion);
    }
  }, [initialQuestion, llmReady]); // eslint-disable-line react-hooks/exhaustive-deps

  async function ask(q: string) {
    if (q.trim().length < 3) return;
    setBusy(true);
    setError(null);
    try {
      const result = await api.ask(item.id, q.trim());
      setTurns((t) => [result, ...t]);
      setQuestion("");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack">
      <section className="card">
        <h2>Ask about the candidate's evidence</h2>
        <p className="muted small">
          Answers are based only on this candidate's resume and the job description, with line references. Asking questions
          never changes the candidate's stage.
        </p>
        {!llmReady && (
          <div className="alert alert-warn">Ask AI is not available right now. Please contact your administrator.</div>
        )}
        <form className="row" onSubmit={(e) => { e.preventDefault(); ask(question); }}>
          <input className="input grow" value={question} maxLength={500} onChange={(e) => setQuestion(e.target.value)}
            placeholder="e.g. How many years of BGP experience does the candidate have?" />
          <button className="btn btn-primary" disabled={busy || question.trim().length < 3}>{busy ? "Thinking…" : "Ask"}</button>
        </form>
        <div className="chips">
          {SUGGESTIONS.map((s) => <button key={s} className="chip" disabled={busy} onClick={() => ask(s)}>{s}</button>)}
        </div>
        <ErrorBox message={error} />
      </section>

      {turns.map((t, i) => (
        <section key={turns.length - i} className="card">
          <p className="question">Q: {t.question}</p>
          <div className="answer">{t.answer}</div>
          <details>
            <summary>View supporting evidence</summary>
            <div className="grid-2">
              <EvidenceList title="Job description" items={t.jd_evidence} prefix="JD" />
              <EvidenceList title="Resume" items={t.resume_evidence} prefix="R" />
            </div>
          </details>
        </section>
      ))}
    </div>
  );
}

function EvidenceList({ title, items, prefix }: { title: string; items: Evidence[]; prefix: string }) {
  return (
    <div>
      <h3>{title}</h3>
      <ul className="plain">
        {items.map((e) => (
          <li key={e.line}>
            <span className={`tag ${prefix === "R" ? "tag-r" : ""}`}>{prefix}{e.line}</span>{e.text}
          </li>
        ))}
      </ul>
    </div>
  );
}
