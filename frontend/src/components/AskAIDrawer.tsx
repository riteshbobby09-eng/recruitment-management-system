import { useEffect, useRef } from "react";
import { Sparkles, X } from "lucide-react";
import type { Case } from "../api";
import QATab from "./QATab";

interface Props {
  item: Case;
  llmReady: boolean;
  open: boolean;
  initialQuestion?: string;
  onClose: () => void;
}

/** Side panel for recruiter Q&A; stays mounted so the conversation survives closing it. */
export default function AskAIDrawer({ item, llmReady, open, initialQuestion, onClose }: Props) {
  const closeButton = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    closeButton.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  return (
    <div className={`drawer-root ${open ? "open" : ""}`} aria-hidden={!open}>
      <div className="drawer-backdrop" onClick={onClose} />
      <aside className="drawer" role="dialog" aria-modal="true" aria-labelledby="ask-ai-title">
        <div className="drawer-head">
          <h2 id="ask-ai-title"><Sparkles size={18} aria-hidden="true" /> Ask AI about {item.candidate_name ?? "this candidate"}</h2>
          <button ref={closeButton} className="icon-btn" aria-label="Close Ask AI" onClick={onClose}><X size={18} /></button>
        </div>
        <div className="drawer-body">
          <QATab item={item} llmReady={llmReady} initialQuestion={open ? initialQuestion : undefined} />
        </div>
      </aside>
    </div>
  );
}
