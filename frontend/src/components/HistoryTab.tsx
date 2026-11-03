import type { Case } from "../api";
import { STAGE_LABEL, formatDate, roundLabel } from "./ui";
import type { Stage } from "../api";

export default function HistoryTab({ item }: { item: Case }) {
  const entries = [...item.history].reverse();
  return (
    <section className="card">
      <h2>Candidature history</h2>
      {entries.length === 0 ? (
        <p className="muted">No interviews scheduled yet. Analysed {formatDate(item.created_at)}.</p>
      ) : (
        <ol className="timeline">
          {entries.map((h, i) => (
            <li key={i} className={`tl-${h.type}`}>
              <small className="muted">{h.at ? formatDate(h.at) : ""}</small>
              {h.type === "invite" && (
                <p><b>{roundLabel(h.round)} invite sent</b> to {h.details?.candidate_email} and {h.details?.panel_emails.join(", ")} for{" "}
                  {h.details?.interview_date} {h.details?.interview_time}
                  {h.event?.meet_link && <> · <a href={h.event.meet_link} target="_blank" rel="noreferrer">Meet link</a></>}</p>
              )}
              {h.type === "invite_cancelled" && <p><b>{roundLabel(h.round)} draft cancelled</b>. No invite was sent.</p>}
              {h.type === "candidature_closed" && (
                <p><b>Candidature closed</b> ({h.decision === "SELECTED" ? "Selected" : "Rejected"}){h.note ? `: ${h.note}` : ""}</p>
              )}
              {h.type === "feedback" && (
                <p><b>{h.decision}</b> at {STAGE_LABEL[h.stage as Stage] ?? h.stage}: {h.note}</p>
              )}
            </li>
          ))}
          <li><small className="muted">{formatDate(item.created_at)}</small><p><b>Case created</b> from {item.resume_filename}</p></li>
        </ol>
      )}
    </section>
  );
}
