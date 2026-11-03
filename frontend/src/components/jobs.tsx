import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, type CaseSummary, type JobOpening } from "../api";

const STORAGE_KEY = "rms.selectedJob";

interface JobsState {
  jobs: JobOpening[] | null;
  /** The opening the recruiter is working on; null means all openings. */
  selected: number | null;
  select: (slot: number | null) => void;
  reload: () => void;
}

const JobsContext = createContext<JobsState>({ jobs: null, selected: null, select: () => undefined, reload: () => undefined });

function readSelected(): number | null {
  try {
    const value = Number(localStorage.getItem(STORAGE_KEY));
    return value >= 1 && value <= 4 ? value : null;
  } catch {
    return null;
  }
}

export function JobsProvider({ children }: { children: React.ReactNode }) {
  const [jobs, setJobs] = useState<JobOpening[] | null>(null);
  const [selected, setSelected] = useState<number | null>(readSelected);

  const reload = useCallback(() => {
    api.listJobs().then(setJobs).catch(() => setJobs([]));
  }, []);
  useEffect(reload, [reload]);

  const select = useCallback((slot: number | null) => {
    setSelected(slot);
    try {
      if (slot) localStorage.setItem(STORAGE_KEY, String(slot));
      else localStorage.removeItem(STORAGE_KEY);
    } catch {
      // Remembering the choice is a convenience only.
    }
  }, []);

  return <JobsContext.Provider value={{ jobs, selected, select, reload }}>{children}</JobsContext.Provider>;
}

export function useJobs() {
  return useContext(JobsContext);
}

export function jobLabel(job: Pick<JobOpening, "slot" | "title">) {
  return `Job Position ${job.slot} · ${job.title ?? "Empty slot"}`;
}

/** Filter value: "all", a slot number as text, or "none" for evaluations made before job openings existed. */
export function matchesJobFilter(c: Pick<CaseSummary, "job_id">, filter: string) {
  if (filter === "all") return true;
  if (filter === "none") return c.job_id == null;
  return c.job_id === Number(filter);
}

export function JobFilterSelect({ id, value, onChange, className = "input" }: {
  id?: string; value: string; onChange: (v: string) => void; className?: string;
}) {
  const { jobs } = useJobs();
  return (
    <select id={id} className={className} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="all">All job positions</option>
      {(jobs ?? []).map((j) => <option key={j.slot} value={String(j.slot)}>{jobLabel(j)}</option>)}
      <option value="none">Earlier evaluations (no position)</option>
    </select>
  );
}
