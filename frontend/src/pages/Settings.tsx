import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, type SettingsStatus } from "../api";
import { ErrorBox } from "../components/ui";

function LlmCard({ status, onSaved }: { status: SettingsStatus; onSaved: (s: SettingsStatus) => void }) {
  const [provider, setProvider] = useState(status.llm.provider === "groq" ? "groq" : "openrouter");
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ tone: string; text: string } | null>(null);

  async function act(action: () => Promise<string>) {
    setBusy(true);
    setMessage(null);
    try {
      setMessage({ tone: "good", text: await action() });
    } catch (e) {
      setMessage({ tone: "bad", text: (e as Error).message });
    } finally {
      setBusy(false);
    }
  }

  const save = () => act(async () => {
    onSaved(await api.saveLlmKey(provider, key.trim()));
    setKey("");
    const t = await api.testLlm();
    return `Saved. Ask AI is working (answered in ${t.seconds}s).`;
  });
  const test = () => act(async () => {
    const t = await api.testLlm();
    return `Ask AI is working (answered in ${t.seconds}s).`;
  });
  const backupReady = status.llm.fallbacks.some((f) => f.key_present);

  return (
    <section className="card">
      <h2>Ask AI</h2>
      <dl className="details">
        <dt>Status</dt><dd>{status.llm.key_present ? <span className="badge badge-good">Ready</span> : <span className="badge badge-warn">Not configured</span>}</dd>
        <dt>Backup service</dt>
        <dd>
          {backupReady ? <span className="badge badge-good">Available</span> : <span className="badge badge-neutral">Not configured</span>}
          <div className="muted small">Used automatically when the main service is busy.</div>
        </dd>
      </dl>
      {status.llm.ui_key_entry ? (
        <>
          <div className="row">
            <select className="input" value={provider} onChange={(e) => setProvider(e.target.value)}>
              <option value="openrouter">OpenRouter (free models)</option>
              <option value="groq">Groq (free tier)</option>
            </select>
            <input className="input grow" type="password" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)}
              placeholder={provider === "openrouter" ? "sk-or-v1-…" : "gsk_…"} />
            <button className="btn btn-primary" disabled={busy || key.trim().length < 10} onClick={save}>{busy ? "Saving…" : "Save & test"}</button>
            {status.llm.key_present && <button className="btn" disabled={busy} onClick={test}>Test connection</button>}
          </div>
          <p className="muted small">
            Get a free key at {provider === "openrouter" ? "openrouter.ai/keys" : "console.groq.com/keys"}. It's saved only in{" "}
            <code>backend/.env</code> on this computer; no restart needed.
          </p>
        </>
      ) : (
        <p className="muted small">Keys are managed in the server environment for this deployment.</p>
      )}
      {message && <div className={`alert alert-${message.tone}`}>{message.text}</div>}
    </section>
  );
}

export default function Settings() {
  const [status, setStatus] = useState<SettingsStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [params] = useSearchParams();
  const oauthResult = params.get("calendar");

  const load = () => api.settings().then(setStatus).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);

  async function uploadSecret(file: File | undefined) {
    if (!file) return;
    setError(null);
    try {
      await api.uploadClientSecret(file);
      load();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function connect() {
    setError(null);
    try {
      window.location.href = (await api.calendarAuthUrl()).url;
    } catch (e) {
      setError((e as Error).message);
    }
  }

  if (!status) return <><ErrorBox message={error} /><p className="muted">Loading…</p></>;

  return (
    <>
      <header className="page-head"><div><h1>Settings</h1><p className="muted">Integrations and matching configuration.</p></div></header>
      <ErrorBox message={error} />
      {oauthResult === "connected" && <div className="alert alert-good">Google Calendar connected.</div>}
      {oauthResult === "error" && <div className="alert alert-bad">Google authorization failed: {params.get("reason")}</div>}

      <div className="stack">
        <section className="card">
          <h2>Google Calendar & Meet</h2>
          <p className="muted small">Interview invites are created in the connected Google account's primary calendar, with a Meet link.</p>
          <ol className="steps-list">
            <li>
              <b>OAuth client JSON</b> — {status.calendar.client_configured ? <span className="badge badge-good">Uploaded</span> : <span className="badge badge-warn">Missing</span>}
              <p className="muted small">Google Cloud Console → APIs & Services → Credentials → your <b>Web application</b> OAuth client (its redirect URIs must include the callback URL below) → Download JSON.</p>
              <input type="file" accept=".json,application/json" onChange={(e) => uploadSecret(e.target.files?.[0])} />
            </li>
            <li>
              <b>Authorize</b> — {status.calendar.connected ? <span className="badge badge-good">Connected</span> : <span className="badge badge-warn">Not connected</span>}
              <p className="muted small">Callback URL: <code>{status.calendar.redirect_uri}</code></p>
              <div className="row">
                <button className="btn btn-primary" disabled={!status.calendar.client_configured} onClick={connect}>
                  {status.calendar.connected ? "Reconnect" : "Connect Google Calendar"}
                </button>
                {status.calendar.connected && (
                  <button className="btn" onClick={() => api.calendarDisconnect().then(load)}>Disconnect</button>
                )}
              </div>
            </li>
          </ol>
        </section>

        <LlmCard status={status} onSaved={setStatus} />

        <section className="card">
          <h2>Evaluation settings</h2>
          <dl className="details">
            <dt>Match threshold</dt><dd>{Math.round(status.similarity_threshold * 100)}% (a JD requirement counts as matched at or above this)</dd>
            <dt>Timezone</dt><dd>{status.timezone}</dd>
          </dl>
        </section>
      </div>
    </>
  );
}
