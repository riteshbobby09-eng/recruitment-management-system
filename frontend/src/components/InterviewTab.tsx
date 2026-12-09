import { useContext, useState } from "react";
import { Link } from "react-router-dom";
import { api, type Case } from "../api";
import { IsAdminContext } from "./role";
import { ConfirmButton, ErrorBox, formatDate, roundLabel } from "./ui";

const ROUND: Record<string, string> = { READY_L1: "Round 1 Technical", READY_L2: "Round 2 Technical", READY_HR: "HR Discussion" };
const HOURS = Array.from({ length: 24 }, (_, h) => String(h).padStart(2, "0"));

interface Props {
  item: Case;
  onChange: (c: Case) => void;
  calendarConnected: boolean;
  timezone: string;
}

export default function InterviewTab({ item, onChange, calendarConnected, timezone }: Props) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function run(action: () => Promise<Case>) {
    setBusy(true);
    setError(null);
    try {
      onChange(await action());
    } catch (e) {
      setError((e as Error).message);
      // The server may have recorded a failed send; reload so the screen matches it.
      api.getCase(item.id).then(onChange).catch(() => undefined);
    } finally {
      setBusy(false);
    }
  }

  const stage = item.stage;
  const lastInvite = [...item.history].reverse().find((h) => h.type === "invite");

  if (stage.startsWith("CLOSED_")) {
    return (
      <div className="stack">
        <ErrorBox message={error} />
        <CloseCard item={item} busy={busy} run={run} />
      </div>
    );
  }

  return (
    <div className="stack">
      <ErrorBox message={error} />
      {item.pending_invite ? (
        <ApprovalCard item={item} busy={busy} timezone={timezone} run={run} />
      ) : stage in ROUND ? (
        <InviteForm item={item} busy={busy} calendarConnected={calendarConnected} timezone={timezone} run={run} />
      ) : (
        <FeedbackCard item={item} busy={busy} run={run} lastInvite={lastInvite} />
      )}
    </div>
  );
}

function InviteForm({ item, busy, calendarConnected, timezone, run }: {
  item: Case; busy: boolean; calendarConnected: boolean; timezone: string; run: (a: () => Promise<Case>) => void;
}) {
  const isAdmin = useContext(IsAdminContext);
  const previous = [...item.history].reverse().find((h) => h.type === "invite")?.details;
  const [form, setForm] = useState({
    candidate_name: item.candidate_name ?? "",
    candidate_email: previous?.candidate_email ?? item.metadata.candidate_email ?? "",
    panel: "",
    date: "",
    hour: "",
    minute: "",
    duration: "",
  });
  const set = (key: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
    setForm({ ...form, [key]: e.target.value });
  const missing = [
    ["Candidate name", form.candidate_name.trim()],
    ["Candidate email", form.candidate_email.trim()],
    ["Panel emails", form.panel.trim()],
    ["Interview date", form.date],
    ["Hour", form.hour],
    ["Min", form.minute],
    ["Duration", form.duration],
  ].filter(([, value]) => !value).map(([label]) => label);
  const complete = missing.length === 0;

  function review(e: React.FormEvent) {
    e.preventDefault();
    run(() => api.draftInvite(item.id, {
      candidate_name: form.candidate_name,
      candidate_email: form.candidate_email,
      panel_emails: form.panel.split(/[,;\n]+/).map((s) => s.trim()).filter(Boolean),
      interview_date: form.date,
      interview_time: `${form.hour}:${form.minute}`,
      duration_minutes: Number(form.duration),
    }));
  }

  return (
    <form className="card" onSubmit={review}>
      <h2>Schedule {ROUND[item.stage]} interview</h2>
      {!calendarConnected && (isAdmin ? (
        <div className="alert alert-warn">Google Calendar is not connected. <Link to="/settings">Connect it in Settings</Link> before scheduling.</div>
      ) : (
        <div className="alert alert-warn">Interview invites are not available right now. Please contact your administrator.</div>
      ))}
      <div className="form-grid">
        <label>Candidate name *<input className="input" value={form.candidate_name} onChange={set("candidate_name")} /></label>
        <label>
          Candidate email *<input className="input" type="email" value={form.candidate_email} onChange={set("candidate_email")} />
          {item.metadata.candidate_email && <small className="muted">Pre-filled from the resume. Confirm it's correct.</small>}
        </label>
        <label className="span-2">Panel emails * <small className="muted">(comma or new line separated)</small>
          <textarea className="input" rows={2} value={form.panel} onChange={set("panel")} placeholder="panel1@company.com, panel2@company.com" />
        </label>
        <label>Interview date *<input className="input" type="date" value={form.date} onChange={set("date")} /></label>
        <label>Time ({timezone}) *
          <div className="row">
            <select className="input" value={form.hour} onChange={set("hour")}><option value="">Hour</option>{HOURS.map((h) => <option key={h}>{h}</option>)}</select>
            <select className="input" value={form.minute} onChange={set("minute")}><option value="">Min</option>{["00", "15", "30", "45"].map((m) => <option key={m}>{m}</option>)}</select>
          </div>
        </label>
        <label>Duration *
          <select className="input" value={form.duration} onChange={set("duration")}>
            <option value="">Choose</option>{[30, 45, 60, 90].map((n) => <option key={n} value={n}>{n} min</option>)}
          </select>
        </label>
      </div>
      <button className="btn btn-primary" disabled={busy || !complete}>{busy ? "Checking…" : "Review (no email sent)"}</button>
      {!complete && <p className="muted small">Fill in to continue: <b>{missing.join(", ")}</b></p>}
    </form>
  );
}

function ApprovalCard({ item, busy, timezone, run }: { item: Case; busy: boolean; timezone: string; run: (a: () => Promise<Case>) => void }) {
  const { draft, send_failed } = item.pending_invite!;
  return (
    <section className="card approval">
      <h2>Draft ready — no email sent yet</h2>
      {send_failed && (
        <div className="alert alert-warn">The last send attempt wasn't confirmed. Check Google Calendar first. Retrying reuses the same event, so it never sends twice.</div>
      )}
      <dl className="details">
        <dt>Round</dt><dd>{roundLabel(draft.interview_round)}</dd>
        <dt>Candidate</dt><dd>{draft.candidate_name} &lt;{draft.candidate_email}&gt;</dd>
        <dt>Panel</dt><dd>{draft.panel_emails.join(", ")}</dd>
        <dt>When</dt><dd>{draft.interview_date} at {draft.interview_time} ({timezone}), {draft.duration_minutes} min</dd>
        <dt>Meeting</dt><dd>Google Meet link created with the event</dd>
      </dl>
      <p className="muted small">Approve only after checking every detail. Invites go out to the candidate and the panel immediately.</p>
      <div className="row">
        <ConfirmButton className="btn btn-success" disabled={busy}
          label={busy ? "Sending…" : send_failed ? "Retry send" : "Approve & send real invites"}
          message={`Send real Google Calendar invites to ${draft.candidate_email} and ${draft.panel_emails.length} panel member(s)?`}
          confirmLabel="Yes, send invites" onConfirm={() => run(() => api.decideInvite(item.id, true))} />
        <button className="btn" disabled={busy} onClick={() => run(() => api.decideInvite(item.id, false))}>Cancel draft</button>
      </div>
    </section>
  );
}

function FeedbackCard({ item, busy, run, lastInvite }: {
  item: Case; busy: boolean; run: (a: () => Promise<Case>) => void; lastInvite?: Case["history"][number];
}) {
  const [note, setNote] = useState("");
  const isHR = item.stage === "HR_SCHEDULED";
  function decide(decision: "PASS" | "REJECT") {
    run(async () => {
      const result = await api.feedback(item.id, decision, note);
      setNote("");
      return result;
    });
  }
  return (
    <div className="stack">
      {lastInvite?.event && (
        <section className="card">
          <h2>{roundLabel(lastInvite.round)} — scheduled</h2>
          <dl className="details">
            <dt>When</dt><dd>{lastInvite.details?.interview_date} at {lastInvite.details?.interview_time}</dd>
            <dt>Panel</dt><dd>{lastInvite.details?.panel_emails.join(", ")}</dd>
            <dt>Google Meet</dt><dd>{lastInvite.event.meet_link ? <a href={lastInvite.event.meet_link} target="_blank" rel="noreferrer">{lastInvite.event.meet_link}</a> : "Pending"}</dd>
            <dt>Calendar</dt><dd>{lastInvite.event.calendar_link ? <a href={lastInvite.event.calendar_link} target="_blank" rel="noreferrer">Open event</a> : "Unavailable"}</dd>
          </dl>
        </section>
      )}
      <section className="card">
        <h2>Record interview outcome</h2>
        <p className="muted small">Only your recorded feedback moves the candidate to the next stage.</p>
        <textarea className="input" rows={4} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Interview feedback (required)" />
        <div className="row">
          <button className="btn btn-success" disabled={busy || !note.trim()} onClick={() => decide("PASS")}>{isHR ? "Select candidate" : "Pass to next round"}</button>
          <ConfirmButton className="btn btn-danger" disabled={busy || !note.trim()} label="Reject & close"
            message="Reject and close this candidature? This can't be undone." confirmLabel="Yes, reject" onConfirm={() => decide("REJECT")} />
        </div>
      </section>
    </div>
  );
}

function CloseCard({ item, busy, run }: { item: Case; busy: boolean; run: (a: () => Promise<Case>) => void }) {
  const [note, setNote] = useState("");
  const selected = item.stage === "CLOSED_SELECTED";
  const closure = item.candidature_closed;

  if (closure) {
    return (
      <section className="card">
        <h2>Candidature closed — {closure.final_decision === "SELECTED" ? "Selected" : "Rejected"}</h2>
        <dl className="details">
          <dt>Closed on</dt><dd>{formatDate(closure.at)}</dd>
          <dt>Final match score</dt><dd>{closure.evaluation.overall.toFixed(1)}% ({closure.evaluation.matched_jd}/{closure.evaluation.total_jd} JD requirements)</dd>
          <dt>Interviews held</dt><dd>{closure.interviews}</dd>
          {closure.note && <><dt>Closing note</dt><dd>{closure.note}</dd></>}
        </dl>
        <p className="muted small">The candidate record, interview history and evaluation are saved and listed under Closed candidatures.</p>
      </section>
    );
  }

  return (
    <section className={`card alert ${selected ? "alert-good" : "alert-bad"}`}>
      <h2>Final decision — {selected ? "Selected" : "Rejected"}</h2>
      <p>No further interviews can be scheduled. Close the candidature to archive the final record.</p>
      <label className="stack-label">Closing note (optional)
        <textarea className="input" rows={2} maxLength={4000} value={note} onChange={(e) => setNote(e.target.value)}
          placeholder={selected ? "e.g. Offer accepted, joining 1 Dec" : "e.g. Not a fit for the role"} />
      </label>
      <ConfirmButton disabled={busy} label={busy ? "Closing…" : "Close candidature"} confirmLabel="Yes, close candidature"
        message="Close this candidature? The record, interview history and evaluation are kept, and it moves to Closed candidatures."
        onConfirm={() => run(() => api.closeCandidature(item.id, note))} />
    </section>
  );
}
