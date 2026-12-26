import { useCallback, useEffect, useState, FormEvent } from 'react';
import { Link } from 'react-router';
import {
  AlertTriangle,
  Calendar,
  Check,
  Clock,
  FileText,
  Globe,
  MessageSquare,
  Plus,
  RefreshCw,
  Shield,
} from 'lucide-react';
import { apiFetch } from '../lib/api';

interface BriefingData {
  date: string;
  events: Array<{ id: string; title: string; start: string; end: string; all_day: boolean; protected: boolean }>;
  conflicts: Array<{
    event_a: { title: string };
    event_b: { title: string };
    options: Array<{ id: string; label: string }>;
  }>;
  deadlines: Array<{ id: string; title: string; priority: string; due_at_utc: string | null }>;
  due_reminders: Array<{ id: string; message: string; priority: string }>;
  review_tasks: Array<{ id: string; title: string; postpone_count: number }>;
  recent_failures: Array<{ action: string; error: string }>;
}

interface TaskItem {
  id: string;
  title: string;
  area: string;
  priority: string;
  due_at_utc: string | null;
  postpone_count: number;
  needs_review: boolean;
}

interface AuditReport {
  period: string;
  total_events: number;
  failure_count: number;
  chain_verified: boolean;
  markdown: string;
}

interface AssistantStatus {
  engine: string;
  model: string;
  num_ctx: number;
  voice: { device: string; compute_type: string; vram_mib: number };
  vault: {
    initialized: boolean;
    unlock_providers: string[];
    totp_enabled: boolean;
    risky_totp_stepup: boolean;
    windows_hello: string;
  };
}

type ViewTab = 'board' | 'audit' | 'playbooks' | 'status';

export function WhiteboardPage() {
  const [tab, setTab] = useState<ViewTab>('board');
  const [briefing, setBriefing] = useState<BriefingData | null>(null);
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [audit, setAudit] = useState<AuditReport | null>(null);
  const [playbooks, setPlaybooks] = useState<string[]>([]);
  const [status, setStatus] = useState<AssistantStatus | null>(null);
  const [newTitle, setNewTitle] = useState('');
  const [newPriority, setNewPriority] = useState('normal');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  const loadBoard = useCallback(async () => {
    setError('');
    try {
      const [bRes, tRes] = await Promise.all([
        apiFetch('/v1/assistant/briefing'),
        apiFetch('/v1/assistant/tasks'),
      ]);
      if (bRes.ok) setBriefing(await bRes.json());
      if (tRes.ok) {
        const tJson = await tRes.json();
        setTasks(tJson.tasks ?? []);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not reach local server.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadBoard();
  }, [loadBoard]);

  useEffect(() => {
    if (tab === 'audit') {
      apiFetch('/v1/assistant/audit/report?period=weekly')
        .then((r) => (r.ok ? r.json() : null))
        .then((d) => d && setAudit(d))
        .catch(() => {});
    } else if (tab === 'playbooks') {
      apiFetch('/v1/assistant/browser/playbooks')
        .then((r) => (r.ok ? r.json() : null))
        .then((d) => d && setPlaybooks(d.playbooks ?? []))
        .catch(() => {});
    } else if (tab === 'status') {
      apiFetch('/v1/assistant/status')
        .then((r) => (r.ok ? r.json() : null))
        .then((d) => d && setStatus(d))
        .catch(() => {});
    }
  }, [tab]);

  const handleAddTask = async (e: FormEvent) => {
    e.preventDefault();
    const title = newTitle.trim();
    if (!title) return;
    const res = await apiFetch('/v1/assistant/tasks', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title, priority: newPriority }),
    });
    if (res.ok) {
      setNewTitle('');
      void loadBoard();
    } else {
      setError('Failed to add task.');
    }
  };

  const handleDone = async (id: string) => {
    const res = await apiFetch(`/v1/assistant/tasks/${id}/done`, { method: 'POST' });
    if (res.ok) void loadBoard();
  };

  const handlePostpone = async (id: string) => {
    const res = await apiFetch(`/v1/assistant/tasks/${id}/postpone`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ hours: 24 }),
    });
    if (res.ok) void loadBoard();
  };

  const hasSidebar =
    !!briefing &&
    (briefing.events.length > 0 ||
      briefing.conflicts.length > 0 ||
      briefing.due_reminders.length > 0 ||
      briefing.recent_failures.length > 0);

  return (
    <div className="min-h-full p-4 md:p-8 max-w-6xl mx-auto">
      <header className="flex flex-wrap items-center justify-between gap-3 mb-6">
        <div>
          <h1 className="text-2xl md:text-3xl font-semibold tracking-tight" style={{ color: 'var(--color-text)' }}>
            Whiteboard
          </h1>
          {briefing?.date && (
            <p className="text-sm" style={{ color: 'var(--color-text-tertiary)' }}>
              {briefing.date} · Local-only · Deterministic core
            </p>
          )}
        </div>
        <nav className="flex flex-wrap items-center gap-2 text-xs font-medium">
          {(
            [
              ['board', 'Agenda', Calendar],
              ['audit', 'Audit', FileText],
              ['playbooks', 'Playbooks', Globe],
              ['status', 'Security', Shield],
            ] as const
          ).map(([id, label, Icon]) => (
            <button
              key={id}
              type="button"
              onClick={() => setTab(id)}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg cursor-pointer"
              style={{
                background: tab === id ? 'var(--color-accent)' : 'var(--color-bg-secondary)',
                color: tab === id ? '#fff' : 'var(--color-text-secondary)',
                border: '1px solid var(--color-border)',
              }}
            >
              <Icon size={13} />
              {label}
            </button>
          ))}
          <Link
            to="/chat"
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg"
            style={{
              background: 'var(--color-bg-secondary)',
              color: 'var(--color-text-secondary)',
              border: '1px solid var(--color-border)',
            }}
          >
            <MessageSquare size={13} />
            Chat
          </Link>
          <button
            type="button"
            onClick={() => void loadBoard()}
            className="p-1.5 rounded-lg cursor-pointer"
            style={{
              background: 'var(--color-bg-secondary)',
              color: 'var(--color-text-secondary)',
              border: '1px solid var(--color-border)',
            }}
            aria-label="Refresh whiteboard"
          >
            <RefreshCw size={14} />
          </button>
        </nav>
      </header>

      {error && (
        <div
          className="mb-4 px-4 py-3 rounded-xl text-sm flex items-center gap-2"
          style={{ background: 'rgba(220,38,38,0.12)', color: '#ef4444' }}
        >
          <AlertTriangle size={16} />
          {error}
        </div>
      )}

      {tab === 'board' && (
        <div className={`grid gap-6 ${hasSidebar ? 'lg:grid-cols-3' : 'grid-cols-1'}`}>
          {/* Center whiteboard — larger font for today's agenda & deadlines */}
          <section className={`${hasSidebar ? 'lg:col-span-2' : ''} space-y-6`}>
            <form onSubmit={handleAddTask} className="flex flex-wrap gap-2">
              <input
                value={newTitle}
                onChange={(e) => setNewTitle(e.target.value)}
                placeholder="Add task or deadline (no LLM wait)..."
                className="flex-1 min-w-[200px] px-4 py-2.5 rounded-xl text-base outline-none"
                style={{
                  background: 'var(--color-bg-secondary)',
                  border: '1px solid var(--color-border)',
                  color: 'var(--color-text)',
                }}
              />
              <select
                value={newPriority}
                onChange={(e) => setNewPriority(e.target.value)}
                className="px-3 py-2.5 rounded-xl text-sm"
                style={{
                  background: 'var(--color-bg-secondary)',
                  border: '1px solid var(--color-border)',
                  color: 'var(--color-text)',
                }}
              >
                <option value="urgent">Urgent</option>
                <option value="high">High</option>
                <option value="normal">Normal</option>
                <option value="low">Low</option>
              </select>
              <button
                type="submit"
                className="px-4 py-2.5 rounded-xl text-sm font-medium flex items-center gap-1.5 cursor-pointer"
                style={{ background: 'var(--color-accent)', color: '#fff' }}
              >
                <Plus size={15} />
                Add
              </button>
            </form>

            {loading ? (
              <p className="text-base" style={{ color: 'var(--color-text-tertiary)' }}>
                Loading agenda...
              </p>
            ) : tasks.length === 0 ? (
              <div
                className="rounded-2xl p-6 text-center text-base"
                style={{ background: 'var(--color-bg-secondary)', border: '1px dashed var(--color-border)', color: 'var(--color-text-tertiary)' }}
              >
                Clear whiteboard — nothing urgent queued right now.
              </div>
            ) : (
              <div className="space-y-3">
                <h2 className="text-sm uppercase tracking-wider font-semibold" style={{ color: 'var(--color-text-tertiary)' }}>
                  Today&apos;s Agenda &amp; Tasks
                </h2>
                {tasks.map((t) => (
                  <div
                    key={t.id}
                    className="rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3"
                    style={{ background: 'var(--color-bg-secondary)', border: '1px solid var(--color-border)' }}
                  >
                    <div>
                      <div className="text-lg font-medium" style={{ color: 'var(--color-text)' }}>
                        {t.title}
                      </div>
                      <div className="text-xs mt-1 flex flex-wrap gap-2" style={{ color: 'var(--color-text-tertiary)' }}>
                        <span className="uppercase font-semibold">{t.priority}</span>
                        {t.due_at_utc && <span>Due {t.due_at_utc.slice(0, 16).replace('T', ' ')} UTC</span>}
                        {t.needs_review && (
                          <span style={{ color: '#f59e0b' }}>
                            Postponed {t.postpone_count}× — still relevant?
                          </span>
                        )}
                      </div>
                    </div>
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={() => void handlePostpone(t.id)}
                        className="px-3 py-1.5 rounded-lg text-xs flex items-center gap-1 cursor-pointer"
                        style={{ border: '1px solid var(--color-border)', color: 'var(--color-text-secondary)' }}
                      >
                        <Clock size={12} /> +1d
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleDone(t.id)}
                        className="px-3 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1 cursor-pointer"
                        style={{ background: 'var(--color-accent)', color: '#fff' }}
                      >
                        <Check size={12} /> Done
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* Sidebar renders ONLY when populated (zero empty clutter widgets) */}
          {hasSidebar && briefing && (
            <aside className="space-y-4">
              {briefing.events.length > 0 && (
                <div className="rounded-2xl p-4" style={{ background: 'var(--color-bg-secondary)', border: '1px solid var(--color-border)' }}>
                  <h3 className="text-xs uppercase tracking-wider font-semibold mb-2" style={{ color: 'var(--color-text-tertiary)' }}>
                    Meetings
                  </h3>
                  <ul className="space-y-2 text-sm">
                    {briefing.events.map((ev) => (
                      <li key={ev.id} style={{ color: 'var(--color-text)' }}>
                        <span className="font-medium">{ev.all_day ? 'All day' : ev.start.slice(11, 16)}</span>{' '}
                        {ev.title}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {briefing.conflicts.length > 0 && (
                <div className="rounded-2xl p-4" style={{ background: 'rgba(245,158,11,0.1)', border: '1px solid rgba(245,158,11,0.35)' }}>
                  <h3 className="text-xs uppercase tracking-wider font-semibold mb-2" style={{ color: '#d97706' }}>
                    Schedule Conflicts
                  </h3>
                  {briefing.conflicts.map((c, idx) => (
                    <div key={idx} className="text-sm mb-2">
                      <p className="font-medium">{c.event_a.title} ↔ {c.event_b.title}</p>
                      <ul className="list-disc pl-4 text-xs mt-1 space-y-0.5">
                        {c.options.map((o) => <li key={o.id}>{o.label}</li>)}
                      </ul>
                    </div>
                  ))}
                </div>
              )}

              {briefing.due_reminders.length > 0 && (
                <div className="rounded-2xl p-4" style={{ background: 'var(--color-bg-secondary)', border: '1px solid var(--color-border)' }}>
                  <h3 className="text-xs uppercase tracking-wider font-semibold mb-2" style={{ color: 'var(--color-text-tertiary)' }}>
                    Due Reminders
                  </h3>
                  <ul className="space-y-1.5 text-sm">
                    {briefing.due_reminders.map((r) => (
                      <li key={r.id}>[{r.priority}] {r.message}</li>
                    ))}
                  </ul>
                </div>
              )}

              {briefing.recent_failures.length > 0 && (
                <div className="rounded-2xl p-4" style={{ background: 'rgba(220,38,38,0.08)', border: '1px solid rgba(220,38,38,0.3)' }}>
                  <h3 className="text-xs uppercase tracking-wider font-semibold mb-2" style={{ color: '#ef4444' }}>
                    Recent Failures
                  </h3>
                  <ul className="space-y-1 text-xs">
                    {briefing.recent_failures.map((f, idx) => (
                      <li key={idx}><code>{f.action}</code>: {f.error}</li>
                    ))}
                  </ul>
                </div>
              )}
            </aside>
          )}
        </div>
      )}

      {tab === 'audit' && (
        <section className="rounded-2xl p-5" style={{ background: 'var(--color-bg-secondary)', border: '1px solid var(--color-border)' }}>
          {audit ? (
            <>
              <p className="text-xs mb-3" style={{ color: 'var(--color-text-tertiary)' }}>
                Events: {audit.total_events} · Failures: {audit.failure_count} · Hash chain:{' '}
                <strong>{audit.chain_verified ? 'VERIFIED' : 'TAMPERED'}</strong>
              </p>
              <pre className="whitespace-pre-wrap text-sm">{audit.markdown}</pre>
            </>
          ) : (
            <p className="text-sm" style={{ color: 'var(--color-text-tertiary)' }}>Loading audit report...</p>
          )}
        </section>
      )}

      {tab === 'playbooks' && (
        <section className="rounded-2xl p-5" style={{ background: 'var(--color-bg-secondary)', border: '1px solid var(--color-border)' }}>
          <h2 className="text-base font-medium mb-2">Saved Browser Playbooks</h2>
          {playbooks.length === 0 ? (
            <p className="text-sm" style={{ color: 'var(--color-text-tertiary)' }}>
              No playbooks configured yet. Copy templates from <code>configs/openjarvis/playbooks/</code> into <code>%USERPROFILE%\.openjarvis\playbooks\</code>.
            </p>
          ) : (
            <ul className="list-disc pl-5 text-sm space-y-1">
              {playbooks.map((p) => <li key={p}>{p}</li>)}
            </ul>
          )}
        </section>
      )}

      {tab === 'status' && status && (
        <section className="rounded-2xl p-5 space-y-2 text-sm" style={{ background: 'var(--color-bg-secondary)', border: '1px solid var(--color-border)' }}>
          <div><strong>Inference:</strong> {status.engine} / <code>{status.model}</code> (num_ctx={status.num_ctx})</div>
          <div><strong>Voice:</strong> {status.voice.device} / {status.voice.compute_type} ({status.voice.vram_mib} MiB VRAM)</div>
          <div><strong>Vault initialized:</strong> {String(status.vault.initialized)}</div>
          <div><strong>Unlock providers:</strong> {status.vault.unlock_providers.join(', ')}</div>
          <div><strong>Windows Hello:</strong> {status.vault.windows_hello}</div>
          <div><strong>TOTP enrolled:</strong> {String(status.vault.totp_enabled)} · <strong>Risky step-up:</strong> {String(status.vault.risky_totp_stepup)}</div>
        </section>
      )}
    </div>
  );
}
