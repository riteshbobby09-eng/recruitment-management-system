import { useState } from "react";
import type { CaseSummary, Metadata, Stage, Suitability } from "../api";

/**
 * Two-step button for actions that send email or can't be undone. Confirms on the page itself:
 * browser confirm() popups are silently blocked in some embedded browsers, which made clicks do nothing.
 */
export function ConfirmButton({ label, confirmLabel, message, onConfirm, className = "btn btn-primary", disabled = false }: {
  label: string; confirmLabel: string; message: string; onConfirm: () => void; className?: string; disabled?: boolean;
}) {
  const [asking, setAsking] = useState(false);
  if (!asking) {
    return <button type="button" className={className} disabled={disabled} onClick={() => setAsking(true)}>{label}</button>;
  }
  return (
    <div className="confirm-box" role="alertdialog" aria-label={message}>
      <p>{message}</p>
      <div className="row">
        <button type="button" className={className} disabled={disabled} autoFocus onClick={() => { setAsking(false); onConfirm(); }}>{confirmLabel}</button>
        <button type="button" className="btn" onClick={() => setAsking(false)}>Cancel</button>
      </div>
    </div>
  );
}

export const SUITABILITY: Record<Suitability, { label: string; tone: string; color: string }> = {
  STRONG: { label: "Strong match", tone: "good", color: "#1a7f4b" },
  GOOD: { label: "Good match", tone: "info", color: "#2f5bea" },
  PARTIAL: { label: "Partial match", tone: "warn", color: "#d18a00" },
  WEAK: { label: "Weak match", tone: "bad", color: "#c0392b" },
};

export function SuitabilityBadge({ value }: { value: Suitability }) {
  return <span className={`badge badge-${SUITABILITY[value].tone}`}>{SUITABILITY[value].label}</span>;
}

export function candidateLabel(c: Pick<CaseSummary, "candidate_name" | "resume_filename">) {
  return c.candidate_name ?? c.resume_filename;
}

export function initials(name: string) {
  return name.replace(/\.[a-z]+$/i, "").split(/[\s_\-.]+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("");
}

/** "75%" or "n/a" when there was nothing to measure. */
export function pct(value: number | null | undefined, digits = 0) {
  return value === null || value === undefined ? "n/a" : `${value.toFixed(digits)}%`;
}

export function ScoreRing({ score, suitability, size = 148 }: { score: number; suitability: Suitability; size?: number }) {
  const stroke = 12;
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const { color, label } = SUITABILITY[suitability];
  return (
    <div className="ring" style={{ width: size, height: size }} role="img" aria-label={`Overall match ${score.toFixed(1)}%, ${label}`}>
      <svg width={size} height={size} aria-hidden="true">
        <circle cx={size / 2} cy={size / 2} r={radius} fill="none" stroke="#eef0f3" strokeWidth={stroke} />
        <circle cx={size / 2} cy={size / 2} r={radius} fill="none" stroke={color} strokeWidth={stroke} strokeLinecap="round"
          strokeDasharray={circumference} strokeDashoffset={circumference * (1 - score / 100)}
          transform={`rotate(-90 ${size / 2} ${size / 2})`} />
      </svg>
      <div className="ring-label">
        <b>{score.toFixed(1)}%</b>
        <small style={{ color }}>{label}</small>
      </div>
    </div>
  );
}

export function ScoreBar({ label, hint, value }: { label: string; hint?: string; value: number | null }) {
  return (
    <div className="bar-row">
      <div className="bar-label">
        <span><b>{label}</b>{hint && <small className="muted block">{hint}</small>}</span>
        <span className={value === null ? "muted" : `score score-${scoreTone(value)}`}>{pct(value)}</span>
      </div>
      <div className="bar"><div className={`bar-fill fill-${value === null ? "none" : scoreTone(value)}`} style={{ width: `${value ?? 0}%` }} /></div>
    </div>
  );
}

export const STAGE_LABEL: Record<Stage, string> = {
  READY_L1: "Ready for Round 1",
  L1_SCHEDULED: "Round 1 scheduled",
  READY_L2: "Ready for Round 2",
  L2_SCHEDULED: "Round 2 scheduled",
  READY_HR: "Ready for HR",
  HR_SCHEDULED: "HR scheduled",
  CLOSED_SELECTED: "Selected",
  CLOSED_REJECTED: "Rejected",
};

// Stored records and calendar events keep the backend's round names; recruiters see these.
const ROUND_DISPLAY: Record<string, string> = { "L1 Technical": "Round 1 Technical", "L2 Technical": "Round 2 Technical" };

export function roundLabel(round: string | undefined) {
  return round ? ROUND_DISPLAY[round] ?? round : "";
}

export function StageBadge({ stage }: { stage: Stage }) {
  const tone = stage === "CLOSED_SELECTED" ? "good" : stage === "CLOSED_REJECTED" ? "bad" : stage.endsWith("_SCHEDULED") ? "info" : "neutral";
  return <span className={`badge badge-${tone}`}>{STAGE_LABEL[stage]}</span>;
}

const EXPERIENCE: Record<Metadata["experience_status"], [string, string]> = {
  MEETS_MINIMUM: ["Meets minimum", "good"],
  BELOW_MINIMUM: ["Below minimum", "bad"],
  REVIEW_REQUIRED: ["Review required", "warn"],
};

export function ExperienceBadge({ status }: { status: Metadata["experience_status"] }) {
  const [label, tone] = EXPERIENCE[status];
  return <span className={`badge badge-${tone}`}>{label}</span>;
}

export function scoreTone(score: number) {
  return score >= 70 ? "good" : score >= 40 ? "warn" : "bad";
}

export function ErrorBox({ message }: { message: string | null }) {
  return message ? <div className="alert alert-bad">{message}</div> : null;
}

export function sectionLabel(section: string) {
  return section.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

export function formatDate(iso: string) {
  return new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

const ROUNDS: { label: string; ready: Stage; scheduled: Stage }[] = [
  { label: "Round 1 Technical", ready: "READY_L1", scheduled: "L1_SCHEDULED" },
  { label: "Round 2 Technical", ready: "READY_L2", scheduled: "L2_SCHEDULED" },
  { label: "HR Discussion", ready: "READY_HR", scheduled: "HR_SCHEDULED" },
];
const ORDER: Stage[] = ["READY_L1", "L1_SCHEDULED", "READY_L2", "L2_SCHEDULED", "READY_HR", "HR_SCHEDULED"];

function Step({ state, index, label, note }: { state: string; index: number; label: string; note: string }) {
  return (
    <li className={`step step-${state}`}>
      <span className="step-dot">{state === "done" ? "✓" : state === "failed" ? "✕" : index}</span>
      <span><b>{label}</b><small>{note}</small></span>
    </li>
  );
}

interface StepsInput { stage: Stage; closedAt?: string; candidatureClosedAt?: string }
interface StepInfo { label: string; state: "todo" | "current" | "done" | "failed"; note: string }

/** Round 1 → Round 2 → HR → Final decision → Close candidature, with each step's state. */
export function interviewSteps({ stage, closedAt, candidatureClosedAt }: StepsInput): StepInfo[] {
  const decided = stage.startsWith("CLOSED_");
  // A rejection stops at the round where it happened; a selection has passed every round.
  const position = decided ? ORDER.indexOf((closedAt as Stage) ?? "HR_SCHEDULED") : ORDER.indexOf(stage);
  const rounds = ROUNDS.map((round, i): StepInfo => {
    const start = ORDER.indexOf(round.ready);
    if (position > start + 1 || (decided && position === start + 1 && stage === "CLOSED_SELECTED")) {
      return { label: round.label, state: "done", note: "Passed" };
    }
    if (position === start + 1 && decided) return { label: round.label, state: "failed", note: "Rejected" };
    if (position === start + 1) return { label: round.label, state: "current", note: "Scheduled · awaiting feedback" };
    if (position === start && !decided) return { label: round.label, state: "current", note: "Ready to schedule" };
    return { label: round.label, state: "todo", note: i === 2 ? "HR interview stage" : "Not started" };
  });
  return [
    ...rounds,
    {
      label: "Final Decision",
      state: stage === "CLOSED_SELECTED" ? "done" : stage === "CLOSED_REJECTED" ? "failed" : "todo",
      note: decided ? STAGE_LABEL[stage] : "Selected / Rejected",
    },
    {
      label: "Close Candidature",
      state: candidatureClosedAt ? "done" : decided ? "current" : "todo",
      note: candidatureClosedAt ? `Closed ${formatDate(candidatureClosedAt)}` : decided ? "Ready to close" : "After the final decision",
    },
  ];
}

export function StageStepper(props: StepsInput) {
  return (
    <ol className="stepper stepper-5">
      {interviewSteps(props).map((s, i) => <Step key={s.label} state={s.state} index={i + 1} label={s.label} note={s.note} />)}
    </ol>
  );
}

// The compact list has no room for dates or explanations.
function shortNote(step: StepInfo) {
  if (step.note.startsWith("Closed")) return "Closed";
  if (step.note.startsWith("Scheduled")) return "Scheduled";
  return step.note;
}

/** Compact, read-only list of the same steps, for the candidate's final summary. */
export function PipelineMini(props: StepsInput) {
  return (
    <div className="pipeline-mini">
      <h3 className="eyebrow">Interview pipeline</h3>
      <ol className="plain">
        {interviewSteps(props).map((s) => (
          <li key={s.label} className={`mini-${s.state}`}>
            <span className="mini-dot" aria-hidden="true">{s.state === "done" ? "✓" : s.state === "failed" ? "✕" : ""}</span>
            <span className="grow">
              {s.label}
              {s.state !== "todo" && <small className="block">{shortNote(s)}</small>}
            </span>
          </li>
        ))}
      </ol>
    </div>
  );
}
