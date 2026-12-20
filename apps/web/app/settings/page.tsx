"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "../../lib/api";
import { badgeClass, errorText, money, when } from "../../lib/ui";

type Status = Awaited<ReturnType<typeof api.systemStatus>>;
type Billing = Awaited<ReturnType<typeof api.usage>>;
type Secrets = Awaited<ReturnType<typeof api.secrets>>;

export default function Settings() {
  const [status, setStatus] = useState<Status | null>(null);
  const [billing, setBilling] = useState<Billing | null>(null);
  const [secrets, setSecrets] = useState<Secrets | null>(null);
  const [vaultError, setVaultError] = useState("");
  const [name, setName] = useState("");
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");

  const loadSecrets = useCallback(async () => {
    try {
      setSecrets(await api.secrets());
      setVaultError("");
    } catch (e) {
      setSecrets(null);
      setVaultError(errorText(e));
    }
  }, []);

  useEffect(() => {
    api.systemStatus().then(setStatus).catch(() => {});
    api.usage().then(setBilling).catch(() => {});
    loadSecrets();
  }, [loadSecrets]);

  const saveSecret = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!name.trim() || !value) return;
    setBusy(true);
    setNotice("");
    try {
      await api.putSecret(name.trim(), value);
      setNotice(`Stored ${name.trim().toUpperCase()} — value encrypted, never readable back.`);
      setName("");
      setValue("");
      await loadSecrets();
    } catch (e) {
      setNotice(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  const rotate = async () => {
    setBusy(true);
    setNotice("");
    try {
      const result = await api.rotateSecrets();
      setNotice(`Re-sealed ${result.rotated} secret(s) under ${result.active_key}.`);
      await loadSecrets();
    } catch (e) {
      setNotice(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  const remove = async (secretName: string) => {
    setBusy(true);
    try {
      await api.deleteSecret(secretName);
      await loadSecrets();
    } catch (e) {
      setNotice(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  const quota = billing?.quota_usd ?? 0;
  const spent = billing?.cost_usd ?? 0;
  const usedPct = quota > 0 ? Math.min(100, Math.round((spent / quota) * 100)) : 0;

  return (
    <div>
      <div className="page-head">
        <div>
          <h1>Settings</h1>
          <p>
            What this deployment enforces at runtime, the plan it bills against, and the
            credentials it can use — reported by the running process, not by a config file.
          </p>
        </div>
      </div>

      <div className="card">
        <div className="card-head">
          <h2>Runtime posture</h2>
          {status && (
            <span className={status.auth.mode === "enforced" ? "badge badge-success" : "badge badge-warn"}>
              {status.auth.mode === "enforced" ? "auth enforced" : "dev mode"}
            </span>
          )}
        </div>
        {!status ? (
          <p className="muted">Loading posture…</p>
        ) : (
          <>
            {status.auth.mode !== "enforced" && (
              <div className="alert alert-warn">
                <div>
                  <strong>Authentication is not enforced.</strong> Every caller is treated as the
                  local owner. Set <code>SUPABASE_JWT_SECRET</code> (shared secret) or{" "}
                  <code>SUPABASE_URL</code> + <code>SUPABASE_ANON_KEY</code> before exposing this
                  API.
                </div>
              </div>
            )}
            <div className="stats" style={{ marginTop: 8 }}>
              <div>
                <strong style={{ fontSize: 16 }}>{status.auth.mode}</strong>
                <span>auth mode</span>
              </div>
              <div>
                <strong style={{ fontSize: 16 }}>{status.auth.strict_isolation ? "on" : "dev"}</strong>
                <span>tenant isolation</span>
              </div>
              <div>
                <strong style={{ fontSize: 16 }}>{status.vault.configured ? status.vault.active_key : "off"}</strong>
                <span>secret key</span>
              </div>
              <div>
                <strong>{status.streams.active}</strong>
                <span>open streams</span>
              </div>
              <div>
                <strong>{status.limits.blocked}</strong>
                <span>requests throttled</span>
              </div>
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Rate rule</th>
                    <th className="num">Requests / minute</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(status.limits.rules).map(([rule, limit]) => (
                    <tr key={rule}>
                      <td className="mono">{rule}</td>
                      <td className="num">{limit}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>

      <div className="card">
        <div className="card-head">
          <h2>Plan &amp; spend</h2>
          <span className="badge badge-violet">{billing?.plan ?? "free"}</span>
        </div>
        <div className="stats" style={{ marginTop: 0 }}>
          <div>
            <strong>{money(spent, 2)}</strong>
            <span>spent</span>
          </div>
          <div>
            <strong>{money(quota, 2)}</strong>
            <span>quota</span>
          </div>
          <div>
            <strong>{money(billing?.remaining_usd ?? 0, 2)}</strong>
            <span>remaining</span>
          </div>
        </div>
        <div className="meter" role="progressbar" aria-valuenow={usedPct} aria-valuemin={0} aria-valuemax={100}>
          <span style={{ width: `${usedPct}%` }} />
        </div>
        <p className="small mt-8 mb-0">
          {usedPct}% of the monthly model budget used. Free-tier calls are billed at $0.00 —
          the stub router never charges for work it did not send to a paid provider.
        </p>
      </div>

      <div className="card">
        <div className="card-head">
          <h2>Secrets</h2>
          {secrets?.vault.rotation_pending && <span className="badge badge-warn">rotation pending</span>}
        </div>
        <p className="muted">
          Values are sealed with AES-256-GCM under a versioned key and never returned by the API.
          Rotate by adding a new key on the server, then re-sealing here.
        </p>

        {vaultError ? (
          <div className="alert alert-warn">
            <div>
              <strong>Vault not configured.</strong> {vaultError} Set{" "}
              <code>DEVMIND_KEK_V1</code> to enable encrypted secret storage.
            </div>
          </div>
        ) : (
          <>
            {secrets && secrets.secrets.length > 0 ? (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Name</th>
                      <th>Key</th>
                      <th>Fingerprint</th>
                      <th className="num">Updated</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {secrets.secrets.map((secret) => (
                      <tr key={secret.name}>
                        <td className="mono">{secret.name}</td>
                        <td>
                          <span className={badgeClass(secret.key_id === secrets.vault.active_key ? "ok" : "pending")}>
                            {secret.key_id}
                          </span>
                        </td>
                        <td className="mono small">{secret.fingerprint}</td>
                        <td className="num small">{when(secret.updated_at)}</td>
                        <td className="num">
                          <button className="btn-ghost btn-sm" onClick={() => remove(secret.name)} disabled={busy}>
                            Delete
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="empty">
                <strong>No secrets stored</strong>
                <span>Add a provider token below; builds and agents read it server-side.</span>
              </div>
            )}

            <form onSubmit={saveSecret}>
              <div className="field-row mt-16">
                <div>
                  <label htmlFor="secret-name">Name</label>
                  <input
                    id="secret-name"
                    value={name}
                    onChange={(e) => setName(e.target.value.toUpperCase())}
                    placeholder="GITHUB_TOKEN"
                    autoComplete="off"
                    spellCheck={false}
                  />
                </div>
                <div>
                  <label htmlFor="secret-value">Value</label>
                  <input
                    id="secret-value"
                    type="password"
                    value={value}
                    onChange={(e) => setValue(e.target.value)}
                    placeholder="ghp_…"
                    autoComplete="new-password"
                  />
                </div>
                <div>
                  <button type="submit" disabled={busy || !name.trim() || !value}>
                    Store secret
                  </button>
                </div>
              </div>
            </form>
            <div className="row">
              <button className="btn-secondary btn-sm" onClick={rotate} disabled={busy}>
                Re-seal all under active key
              </button>
              <span className="small">
                active key: <code>{secrets?.vault.active_key ?? "—"}</code>
              </span>
            </div>
          </>
        )}
        {notice && <div className="alert alert-info mt-16">{notice}</div>}
      </div>
    </div>
  );
}
