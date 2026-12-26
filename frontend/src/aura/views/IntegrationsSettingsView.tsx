import { useEffect, useState } from 'react';
import { Bell, BookOpen, Cpu, ExternalLink, Globe, Lock, Mic, Search, ShieldCheck, Smartphone } from 'lucide-react';
import { apiFetch } from '../../lib/api';
import { useAura } from '../auraStore';
import { AuraCard, SectionHeader, StatusPill } from '../components/UiPrimitives';

export function IntegrationsView() {
  const { integrations, playbooks } = useAura();
  const [profiles, setProfiles] = useState<string[]>([]);
  const [profileName, setProfileName] = useState('college');
  const [openUrl, setOpenUrl] = useState('https://');
  const [openMsg, setOpenMsg] = useState('');
  const [fetchUrl, setFetchUrl] = useState('');
  const [fetchOutput, setFetchOutput] = useState('');
  const [fetchBusy, setFetchBusy] = useState(false);

  useEffect(() => {
    apiFetch('/v1/assistant/browser/profiles')
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => d && setProfiles(d.profiles ?? []))
      .catch(() => {});
  }, []);

  const handleOpenProfile = async () => {
    setOpenMsg('');
    const targetUrl = openUrl.trim() === 'https://' || !openUrl.trim() ? 'about:blank' : openUrl.trim();
    const res = await apiFetch('/v1/assistant/browser/open', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ profile: profileName.trim() || 'default', url: targetUrl }),
    });
    if (res.ok) {
      const data = await res.json();
      setOpenMsg(`Launched isolated profile "${data.profile}" (${data.url}).`);
      apiFetch('/v1/assistant/browser/profiles')
        .then((r) => (r.ok ? r.json() : null))
        .then((d) => d && setProfiles(d.profiles ?? []))
        .catch(() => {});
    } else {
      const err = await res.json().catch(() => ({ detail: 'Launch failed' }));
      setOpenMsg(err.detail ?? 'Launch failed');
    }
  };

  const handleFetchPage = async () => {
    const url = fetchUrl.trim();
    if (!url) return;
    setFetchBusy(true);
    setFetchOutput('');
    try {
      const res = await apiFetch('/v1/assistant/browser/fetch', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url }),
      });
      if (res.ok) {
        const data = await res.json();
        setFetchOutput(data.text ?? '');
      } else {
        const err = await res.json().catch(() => ({ detail: 'Fetch failed' }));
        setFetchOutput(`Error: ${err.detail ?? 'Fetch failed'}`);
      }
    } finally {
      setFetchBusy(false);
    }
  };

  const groups: Array<{ id: 'google' | 'device' | 'local_ai'; title: string; subtitle: string; icon: typeof Globe }> = [
    { id: 'google', title: 'Google Workspace', subtitle: 'Least-privilege OAuth scopes; no silent writes or outgoing mail', icon: Globe },
    { id: 'device', title: 'Device Synchronisation', subtitle: 'Windows 11 desktop & Android 16 private mesh (Tailscale + ntfy)', icon: Smartphone },
    { id: 'local_ai', title: 'Local AI & Speech Runtime', subtitle: 'Strictly on-device inference with zero cloud API keys', icon: Cpu },
  ];

  return (
    <div className="space-y-6">
      {groups.map(({ id, title, subtitle, icon: Icon }) => {
        const items = integrations.filter((i) => i.group === id);
        return (
          <section key={id} className="space-y-3">
            <SectionHeader
              title={title}
              subtitle={subtitle}
              action={<Icon size={16} className="text-sky-300 mt-1" />}
            />
            <div className="grid md:grid-cols-2 gap-3.5">
              {items.map((item) => (
                <AuraCard key={item.id} className="p-4 space-y-2.5">
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="text-sm font-medium text-slate-100">{item.name}</h3>
                    <StatusPill
                      label={
                        item.status === 'connected'
                          ? 'Connected'
                          : item.status === 'local_ready'
                            ? 'Local Ready'
                            : item.status === 'paused'
                              ? 'Paused'
                              : 'Setup Pending'
                      }
                      tone={
                        item.status === 'connected'
                          ? 'emerald'
                          : item.status === 'local_ready'
                            ? 'cyan'
                            : 'amber'
                      }
                      dot
                    />
                  </div>
                  <p className="text-xs text-slate-400 leading-relaxed">{item.description}</p>
                  <div className="text-[11px] font-mono text-slate-300 bg-slate-950/50 rounded-lg px-2.5 py-1.5 border border-slate-400/10">
                    {item.permissions}
                  </div>
                  {(item.lastSync || item.detail) && (
                    <div className="text-[11px] text-sky-300/90">{item.lastSync ?? item.detail}</div>
                  )}
                </AuraCard>
              ))}
            </div>
          </section>
        );
      })}

      {/* Live Browser Hub (Open isolated Chromium profile + SSRF-checked public fetch) */}
      <section className="space-y-3">
        <SectionHeader
          title="Browser Hub (Live)"
          subtitle="Open isolated per-account Chromium profiles or fetch public pages safely without exposing logins"
          action={<ExternalLink size={16} className="text-sky-300 mt-1" />}
        />
        <div className="grid lg:grid-cols-2 gap-4">
          <AuraCard className="p-4 space-y-3">
            <div className="text-xs font-medium text-slate-100">Open Isolated Browser Profile</div>
            <div className="flex flex-wrap gap-2">
              <input
                id="aura-browser-profile"
                name="browser-profile"
                value={profileName}
                onChange={(e) => setProfileName(e.target.value)}
                placeholder="college / personal"
                className="w-36 rounded-xl bg-slate-950/60 border border-slate-400/15 px-3 py-2 text-xs text-slate-100 outline-none"
              />
              <input
                id="aura-browser-open-url"
                name="browser-open-url"
                value={openUrl}
                onChange={(e) => setOpenUrl(e.target.value)}
                placeholder="https://example.com"
                className="flex-1 min-w-[160px] rounded-xl bg-slate-950/60 border border-slate-400/15 px-3 py-2 text-xs text-slate-100 outline-none"
              />
              <button
                type="button"
                onClick={() => void handleOpenProfile()}
                className="px-3.5 py-2 rounded-xl text-xs font-medium text-white cursor-pointer"
                style={{ background: 'linear-gradient(135deg, #0ea5e9, #7c3aed)' }}
              >
                Open
              </button>
            </div>
            {profiles.length > 0 && (
              <div className="flex flex-wrap gap-1.5 text-[11px] font-mono text-sky-300">
                {profiles.map((p) => (
                  <button
                    key={p}
                    type="button"
                    onClick={() => setProfileName(p)}
                    className="px-2 py-0.5 rounded bg-slate-900/70 border border-sky-400/25 cursor-pointer"
                  >
                    {p}
                  </button>
                ))}
              </div>
            )}
            {openMsg && <p className="text-[11px] text-emerald-300 font-mono">{openMsg}</p>}
          </AuraCard>

          <AuraCard className="p-4 space-y-3">
            <div className="text-xs font-medium text-slate-100 flex items-center gap-1.5">
              <Search size={13} className="text-violet-300" /> Safe Public Webpage Fetch
            </div>
            <div className="flex gap-2">
              <input
                id="aura-browser-fetch-url"
                name="browser-fetch-url"
                value={fetchUrl}
                onChange={(e) => setFetchUrl(e.target.value)}
                placeholder="https://example.com/news"
                className="flex-1 rounded-xl bg-slate-950/60 border border-slate-400/15 px-3 py-2 text-xs text-slate-100 outline-none"
              />
              <button
                type="button"
                disabled={fetchBusy}
                onClick={() => void handleFetchPage()}
                className="px-3.5 py-2 rounded-xl text-xs font-medium text-white cursor-pointer disabled:opacity-50"
                style={{ background: 'linear-gradient(135deg, #0ea5e9, #7c3aed)' }}
              >
                {fetchBusy ? 'Fetching…' : 'Fetch'}
              </button>
            </div>
            {fetchOutput && (
              <pre className="aura-scroll max-h-36 overflow-y-auto whitespace-pre-wrap rounded-xl bg-slate-950/70 border border-slate-400/10 p-2.5 text-[11px] font-mono text-slate-300">
                {fetchOutput}
              </pre>
            )}
          </AuraCard>
        </div>
      </section>

      {/* Live Browser Playbooks Section (wired to /v1/assistant/browser/playbooks) */}
      <section className="space-y-3">
        <SectionHeader
          title="Browser Playbooks"
          subtitle="Per-profile Chromium automation with zero-exposure encrypted vault injection"
          action={<BookOpen size={16} className="text-violet-300 mt-1" />}
        />
        <AuraCard className="p-5 space-y-3">
          {playbooks.length === 0 ? (
            <div className="text-xs text-slate-400 space-y-1.5 leading-relaxed">
              <p className="text-slate-200 font-medium">No active playbooks installed yet.</p>
              <p className="font-mono text-[11px] text-slate-400">
                Copy starter templates from <code>configs/openjarvis/playbooks/</code> (college_attendance, tpo_drives, volp_deadlines) into <code>%USERPROFILE%\.openjarvis\playbooks\</code> and fill selectors once.
              </p>
            </div>
          ) : (
            <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
              {playbooks.map((pb) => (
                <div
                  key={pb}
                  className="rounded-xl px-3.5 py-2.5 font-mono text-xs text-sky-200 bg-slate-950/60 border border-sky-400/25"
                >
                  {pb}
                </div>
              ))}
            </div>
          )}
        </AuraCard>
      </section>
    </div>
  );
}

export function SettingsView() {
  const { status, autoPause, setAutoPause, continuousMode, setContinuousMode, demoMode, setDemoMode } = useAura();
  const [quietHours, setQuietHours] = useState(true);
  const [riskyStepUp, setRiskyStepUp] = useState(true);

  return (
    <div className="space-y-5 max-w-4xl">
      {/* Live Vault & Local Hardware Security */}
      <AuraCard className="p-5 space-y-4">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <ShieldCheck size={18} className="text-emerald-400" />
            <h2 className="text-sm font-medium text-slate-100">Security, Vault &amp; Local AI</h2>
          </div>
          <StatusPill label="Strict Local-Only" tone="emerald" dot />
        </div>
        <div className="grid sm:grid-cols-2 gap-3 font-mono text-xs">
          {[
            ['Inference Engine', status ? `${status.engine} · ${status.model}` : 'ollama · qwen3.5:4b'],
            ['Context Window', `JARVIS_NUM_CTX = ${status?.num_ctx ?? 4096}`],
            ['Voice Pipeline', status ? `${status.voice.device} / ${status.voice.compute_type} (${status.voice.vram_mib} MiB VRAM)` : 'cpu / int8 (0 MiB VRAM)'],
            ['Windows Hello', status?.vault.windows_hello ?? 'Checking…'],
            ['Vault Initialized', String(status?.vault.initialized ?? false)],
            ['Unlock Providers', status?.vault.unlock_providers?.join(', ') ?? 'windows_hello'],
            ['TOTP Enrolled', String(status?.vault.totp_enabled ?? false)],
            ['Telemetry', status?.telemetry_enabled ? 'ON' : 'DISABLED'],
          ].map(([k, v]) => (
            <div key={k} className="rounded-xl px-3.5 py-2.5 bg-slate-950/55 border border-slate-400/10">
              <div className="text-[10px] uppercase tracking-wider text-slate-400">{k}</div>
              <div className="text-slate-100 mt-0.5">{v}</div>
            </div>
          ))}
        </div>
      </AuraCard>

      {/* Voice Settings */}
      <AuraCard className="p-5 space-y-3.5">
        <div className="flex items-center gap-2 text-sm font-medium text-slate-100">
          <Mic size={16} className="text-sky-300" /> Voice &amp; Capture Controls
        </div>
        <label className="flex items-center justify-between gap-4 text-xs cursor-pointer">
          <div>
            <div className="text-slate-100 font-medium">Lecture / Call Auto-Pause</div>
            <div className="text-slate-400 text-[11px]">Automatically pause passive listening during scheduled calls or classes.</div>
          </div>
          <input type="checkbox" checked={autoPause} onChange={(e) => setAutoPause(e.target.checked)} className="accent-sky-400 w-4 h-4" />
        </label>
        <label className="flex items-center justify-between gap-4 text-xs cursor-pointer pt-2 border-t border-slate-400/10">
          <div>
            <div className="text-slate-100 font-medium">Continuous conversation mode</div>
            <div className="text-slate-400 text-[11px]">Keep microphone ready across follow-up turns in Assistant screen.</div>
          </div>
          <input type="checkbox" checked={continuousMode} onChange={(e) => setContinuousMode(e.target.checked)} className="accent-sky-400 w-4 h-4" />
        </label>
      </AuraCard>

      {/* Privacy, Permissions & Notifications */}
      <AuraCard className="p-5 space-y-3.5">
        <div className="flex items-center gap-2 text-sm font-medium text-slate-100">
          <Lock size={16} className="text-violet-300" /> Privacy &amp; Approval Policy
        </div>
        <label className="flex items-center justify-between gap-4 text-xs cursor-pointer">
          <div>
            <div className="text-slate-100 font-medium">Require fresh non-voice confirmation for risky actions</div>
            <div className="text-slate-400 text-[11px]">Enforced for sending email, deleting events, rescheduling, and saving memory.</div>
          </div>
          <input type="checkbox" checked={riskyStepUp} onChange={(e) => setRiskyStepUp(e.target.checked)} className="accent-violet-400 w-4 h-4" />
        </label>
        <label className="flex items-center justify-between gap-4 text-xs cursor-pointer pt-2 border-t border-slate-400/10">
          <div>
            <div className="text-slate-100 font-medium flex items-center gap-1.5">
              <Bell size={13} className="text-sky-300" /> Respect quiet hours for non-urgent alerts
            </div>
            <div className="text-slate-400 text-[11px]">Batches low-priority reminders while keeping urgent deadlines immediate.</div>
          </div>
          <input type="checkbox" checked={quietHours} onChange={(e) => setQuietHours(e.target.checked)} className="accent-sky-400 w-4 h-4" />
        </label>
        <label className="flex items-center justify-between gap-4 text-xs cursor-pointer pt-2 border-t border-slate-400/10">
          <div>
            <div className="text-slate-100 font-medium">Show Demo Preview Data for unlinked connectors</div>
            <div className="text-slate-400 text-[11px]">Turn OFF to view strictly live local databases (tasks.db, audit_events.db, playbooks).</div>
          </div>
          <input type="checkbox" checked={demoMode} onChange={(e) => setDemoMode(e.target.checked)} className="accent-violet-400 w-4 h-4" />
        </label>
      </AuraCard>
    </div>
  );
}
