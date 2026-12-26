import { useCallback, useEffect, useMemo, useRef, useState, FormEvent } from 'react';
import { Link, useNavigate } from 'react-router';
import {
  AlertTriangle,
  AudioWaveform,
  BookOpen,
  Calendar,
  Check,
  CheckSquare,
  Clock,
  Cpu,
  LayoutGrid,
  Lock,
  Menu,
  MessageSquare,
  Mic,
  MicOff,
  Pause,
  Plus,
  RefreshCw,
  Settings,
  Shield,
  ShieldCheck,
  Smartphone,
  Terminal,
  Unlock,
  X,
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
  due_reminders: Array<{ id: string; message: string; priority: string; dismiss_count?: number }>;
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

interface VoiceRouteResult {
  route: 'deterministic' | 'needs_confirm' | 'llm';
  intent: string | null;
  message: string;
}

type ViewTab = 'board' | 'playbooks' | 'audit' | 'security';
type VoiceState = 'ready' | 'listening' | 'muted' | 'paused';

const PRIORITY_META: Record<string, { dot: string; label: string; color: string }> = {
  urgent: { dot: '#fb7185', label: 'Urgent', color: '#fb7185' },
  high: { dot: '#f59e0b', label: 'High', color: '#fbbf24' },
  normal: { dot: '#38bdf8', label: 'Normal', color: '#7dd3fc' },
  low: { dot: '#94a3b8', label: 'Low', color: '#94a3b8' },
};

function greetingForHour(hour: number): string {
  if (hour < 5) return 'Quiet night';
  if (hour < 12) return 'Good morning';
  if (hour < 17) return 'Good afternoon';
  return 'Good evening';
}

export function WhiteboardPage() {
  const navigate = useNavigate();
  const [tab, setTab] = useState<ViewTab>('board');
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  const [briefing, setBriefing] = useState<BriefingData | null>(null);
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [audit, setAudit] = useState<AuditReport | null>(null);
  const [playbooks, setPlaybooks] = useState<string[]>([]);
  const [status, setStatus] = useState<AssistantStatus | null>(null);

  const [newTitle, setNewTitle] = useState('');
  const [newPriority, setNewPriority] = useState<'urgent' | 'high' | 'normal' | 'low'>('normal');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  // Voice-first local state
  const [voiceState, setVoiceState] = useState<VoiceState>('ready');
  const [autoPause, setAutoPause] = useState(true);
  const [lastTranscript, setLastTranscript] = useState('');
  const [lastRoute, setLastRoute] = useState<VoiceRouteResult | null>(null);
  const [mediaActive, setMediaActive] = useState(false);
  const streamRef = useRef<MediaStream | null>(null);

  const loadBoard = useCallback(async () => {
    setError('');
    try {
      const [bRes, tRes, sRes] = await Promise.all([
        apiFetch('/v1/assistant/briefing'),
        apiFetch('/v1/assistant/tasks'),
        apiFetch('/v1/assistant/status'),
      ]);
      if (bRes.ok) setBriefing(await bRes.json());
      if (tRes.ok) {
        const tJson = await tRes.json();
        setTasks(tJson.tasks ?? []);
      }
      if (sRes.ok) setStatus(await sRes.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Cannot reach local backend.');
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
    } else if (tab === 'security') {
      apiFetch('/v1/assistant/status')
        .then((r) => (r.ok ? r.json() : null))
        .then((d) => d && setStatus(d))
        .catch(() => {});
    }
  }, [tab]);

  // Clean up mic stream on unmount
  useEffect(() => {
    return () => {
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((tr) => tr.stop());
        streamRef.current = null;
      }
    };
  }, []);

  // Hold Space shortcut (when not typing in an input)
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const isField = target && ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName);
      if (e.code === 'Space' && !isField && !e.repeat && tab === 'board') {
        e.preventDefault();
        void handleVoiceToggle();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  });

  const stopMic = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((tr) => tr.stop());
      streamRef.current = null;
    }
    setMediaActive(false);
  }, []);

  const handleToggleMute = useCallback(() => {
    if (voiceState === 'muted') {
      setVoiceState(autoPause ? 'ready' : 'ready');
    } else {
      stopMic();
      setVoiceState('muted');
      setLastRoute({ route: 'deterministic', intent: 'mute_mic', message: 'Mic muted · Hardware capture stopped' });
    }
  }, [voiceState, autoPause, stopMic]);

  const handleVoiceToggle = useCallback(async () => {
    if (voiceState === 'muted') return;
    if (voiceState === 'listening') {
      stopMic();
      setVoiceState('ready');
      return;
    }
    setError('');
    setVoiceState('listening');
    // Request local mic stream strictly in browser memory (never sent to cloud).
    try {
      if (navigator.mediaDevices?.getUserMedia) {
        const s = await navigator.mediaDevices.getUserMedia({ audio: true });
        streamRef.current = s;
        setMediaActive(true);
        setLastRoute({
          route: 'deterministic',
          intent: null,
          message: 'Mic active locally (RAM-only) · Type command or tap orb to stop',
        });
      } else {
        setLastRoute({
          route: 'deterministic',
          intent: null,
          message: 'Mic unavailable in this browser context · Use the command bar below',
        });
        setVoiceState('ready');
      }
    } catch {
      setVoiceState('ready');
      setLastRoute({
        route: 'deterministic',
        intent: null,
        message: 'Mic permission denied · Use the command bar below',
      });
    }
  }, [voiceState, stopMic]);

  const routeCommand = useCallback(async (text: string) => {
    setLastTranscript(text);
    const res = await apiFetch('/v1/assistant/voice/route', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
    });
    if (!res.ok) return null;
    const data = (await res.json()) as VoiceRouteResult;
    setLastRoute(data);
    if (data.intent === 'mute_mic') {
      stopMic();
      setVoiceState('muted');
    } else if (data.intent === 'unmute_mic') {
      setVoiceState('ready');
    } else if (data.intent === 'daily_briefing' || data.intent === 'list_tasks' || data.intent === 'deadlines') {
      void loadBoard();
    } else if (data.intent === 'check_attendance' || data.intent === 'check_tpo' || data.intent === 'check_volp') {
      setTab('playbooks');
    }
    return data;
  }, [loadBoard, stopMic]);

  const handleCommandSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const text = newTitle.trim();
    if (!text) return;
    setNewTitle('');

    // First test deterministic command router; if it matches a command, execute locally!
    const routed = await routeCommand(text);
    if (routed && (routed.route === 'deterministic' || routed.route === 'needs_confirm')) {
      return;
    }

    // Otherwise add immediately as a deterministic task (zero LLM wait).
    const res = await apiFetch('/v1/assistant/tasks', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title: text, priority: newPriority }),
    });
    if (res.ok) {
      setLastRoute({
        route: 'deterministic',
        intent: 'add_task',
        message: `Added '${text}' (${newPriority}) · No LLM needed`,
      });
      void loadBoard();
    } else {
      setError('Failed to save task.');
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

  const dateLabel = useMemo(() => {
    try {
      return new Date().toLocaleDateString('en-GB', {
        weekday: 'long',
        day: '2-digit',
        month: 'short',
        year: 'numeric',
      });
    } catch {
      return briefing?.date ?? '';
    }
  }, [briefing?.date]);

  const greeting = useMemo(() => greetingForHour(new Date().getHours()), []);

  const hasSidebar =
    !!briefing &&
    (briefing.events.length > 0 ||
      briefing.conflicts.length > 0 ||
      briefing.due_reminders.length > 0 ||
      briefing.recent_failures.length > 0);

  const navButtons: Array<{ id: ViewTab; label: string; icon: typeof LayoutGrid }> = [
    { id: 'board', label: 'Whiteboard', icon: LayoutGrid },
    { id: 'playbooks', label: 'Playbooks', icon: BookOpen },
    { id: 'audit', label: 'Audit', icon: CheckSquare },
    { id: 'security', label: 'Security', icon: Shield },
  ];

  const orbSubtext =
    voiceState === 'muted'
      ? 'Mic Muted · Capture Stopped'
      : voiceState === 'listening'
        ? mediaActive
          ? 'Listening Locally · Tap to Stop'
          : 'Starting Local Mic…'
        : 'Tap to Speak · or Hold Space';

  const orbColor =
    voiceState === 'muted'
      ? '#fb7185'
      : voiceState === 'listening'
        ? '#38bdf8'
        : '#7bd0ff';

  return (
    <div className="oj-obsidian-canvas h-screen h-dvh w-full flex flex-col md:flex-row font-sans overflow-y-auto overflow-x-hidden">
      {/* Desktop Left Navigation Rail (Obsidian Glass) */}
      <aside
        className={`fixed md:sticky top-0 left-0 z-40 h-screen w-64 shrink-0 flex flex-col justify-between p-4 oj-glass transition-transform duration-200 ${
          mobileNavOpen ? 'translate-x-0' : '-translate-x-full md:translate-x-0'
        }`}
        style={{ borderTop: 'none', borderBottom: 'none', borderLeft: 'none' }}
      >
        <div className="flex flex-col gap-6">
          {/* Brand Header */}
          <div className="flex items-center justify-between px-1.5 pt-1">
            <div className="flex items-center gap-2.5">
              <div
                className="w-8 h-8 rounded-lg flex items-center justify-center"
                style={{
                  background: 'rgba(56, 189, 248, 0.14)',
                  border: '1px solid rgba(56, 189, 248, 0.35)',
                  color: '#38bdf8',
                }}
              >
                <AudioWaveform size={17} />
              </div>
              <span className="text-base font-semibold tracking-tight text-slate-100">
                Jarvis Local
              </span>
            </div>
            <div className="flex items-center gap-1.5">
              <span
                className="font-mono text-[10px] tracking-widest px-2 py-0.5 rounded-full"
                style={{
                  background: 'rgba(52, 211, 153, 0.12)',
                  color: '#34d399',
                  border: '1px solid rgba(52, 211, 153, 0.3)',
                }}
              >
                LOCAL
              </span>
              <button
                type="button"
                onClick={() => setMobileNavOpen(false)}
                className="md:hidden p-1 text-slate-400 hover:text-slate-100 cursor-pointer"
                aria-label="Close navigation"
              >
                <X size={16} />
              </button>
            </div>
          </div>

          {/* Primary Navigation */}
          <nav aria-label="Main Navigation" className="flex flex-col gap-1">
            {navButtons.map(({ id, label, icon: Icon }) => {
              const active = tab === id;
              return (
                <button
                  key={id}
                  type="button"
                  onClick={() => {
                    setTab(id);
                    setMobileNavOpen(false);
                  }}
                  className="flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-all cursor-pointer text-left"
                  style={{
                    color: active ? '#8ed5ff' : '#94a3b8',
                    background: active ? 'rgba(56, 189, 248, 0.1)' : 'transparent',
                    borderLeft: active ? '2px solid #38bdf8' : '2px solid transparent',
                  }}
                >
                  <Icon size={17} />
                  <span>{label}</span>
                </button>
              );
            })}

            <button
              type="button"
              onClick={() => {
                setMobileNavOpen(false);
                navigate('/chat');
              }}
              className="flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-all cursor-pointer text-left text-slate-400 hover:text-slate-100 hover:bg-white/5"
              style={{ borderLeft: '2px solid transparent' }}
            >
              <MessageSquare size={17} />
              <span>Chat</span>
            </button>

            <Link
              to="/settings"
              onClick={() => setMobileNavOpen(false)}
              className="flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-all text-slate-400 hover:text-slate-100 hover:bg-white/5"
              style={{ borderLeft: '2px solid transparent' }}
            >
              <Settings size={17} />
              <span>Settings</span>
            </Link>
          </nav>
        </div>

        {/* Bottom System Status Card */}
        <div className="oj-glass rounded-xl p-3.5 space-y-2 text-[11px] font-mono">
          <div className="flex items-center justify-between text-slate-300">
            <span className="flex items-center gap-1.5 font-medium">
              <Cpu size={13} className="text-sky-400" />
              System Status
            </span>
            <span className="w-2 h-2 rounded-full bg-emerald-400" />
          </div>
          <div className="text-slate-400 leading-relaxed">
            <div>
              {status ? `Ollama · ${status.model}` : 'Local-Only · Ollama'}
            </div>
            <div>
              {status
                ? `${status.voice.vram_mib} MiB Voice VRAM · ctx ${status.num_ctx}`
                : '0 MiB Voice VRAM'}
            </div>
            <div className="text-emerald-400">
              Windows Hello: {status?.vault.windows_hello ?? 'Checking…'}
            </div>
          </div>
        </div>
      </aside>

      {/* Mobile Drawer Backdrop */}
      {mobileNavOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/60 md:hidden"
          onClick={() => setMobileNavOpen(false)}
        />
      )}

      {/* Main Content Stage */}
      <div className="flex-1 flex flex-col min-w-0 pb-44 md:pb-10">
        {/* Top Bar */}
        <header
          className="sticky top-0 z-20 px-4 md:px-8 py-4 flex flex-wrap items-center justify-between gap-3"
          style={{
            background: 'rgba(7, 9, 13, 0.72)',
            backdropFilter: 'blur(18px)',
            WebkitBackdropFilter: 'blur(18px)',
            borderBottom: '1px solid rgba(148, 163, 184, 0.1)',
          }}
        >
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileNavOpen(true)}
              className="md:hidden p-2 rounded-lg oj-glass text-slate-300 cursor-pointer"
              aria-label="Open menu"
            >
              <Menu size={18} />
            </button>
            <div>
              <p className="font-mono text-[11px] tracking-wider text-slate-400 uppercase">
                {dateLabel}
              </p>
              <h1 className="text-xl md:text-2xl font-medium tracking-tight text-slate-50">
                {greeting}
                {tasks.length === 0 ? ' — clear ahead' : ` — ${tasks.length} active`}
              </h1>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 font-mono text-[10px] tracking-widest uppercase">
            <span
              className="flex items-center gap-1.5 px-2.5 py-1 rounded-full"
              style={{
                background: 'rgba(52, 211, 153, 0.12)',
                color: '#34d399',
                border: '1px solid rgba(52, 211, 153, 0.28)',
              }}
            >
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
              Local Only
            </span>
            <span
              className="flex items-center gap-1.5 px-2.5 py-1 rounded-full"
              style={{
                background: status?.vault.initialized
                  ? 'rgba(52, 211, 153, 0.1)'
                  : 'rgba(148, 163, 184, 0.1)',
                color: status?.vault.initialized ? '#34d399' : '#cbd5e1',
                border: '1px solid rgba(148, 163, 184, 0.2)',
              }}
            >
              {status?.vault.initialized ? <Unlock size={11} /> : <Lock size={11} />}
              {status?.vault.initialized ? 'Vault Ready' : 'Vault Setup'}
            </span>
            <span
              className="flex items-center gap-1.5 px-2.5 py-1 rounded-full"
              style={{
                background:
                  voiceState === 'muted'
                    ? 'rgba(251, 113, 133, 0.12)'
                    : 'rgba(56, 189, 248, 0.12)',
                color: voiceState === 'muted' ? '#fb7185' : '#38bdf8',
                border: `1px solid ${
                  voiceState === 'muted'
                    ? 'rgba(251, 113, 133, 0.3)'
                    : 'rgba(56, 189, 248, 0.3)'
                }`,
              }}
            >
              <span
                className="w-1.5 h-1.5 rounded-full"
                style={{ background: orbColor }}
              />
              {voiceState === 'muted' ? 'Mic Muted' : voiceState === 'listening' ? 'Listening' : 'Mic Ready'}
            </span>
            {briefing && briefing.conflicts.length > 0 && (
              <span
                className="flex items-center gap-1.5 px-2.5 py-1 rounded-full"
                style={{
                  background: 'rgba(245, 158, 11, 0.14)',
                  color: '#fbbf24',
                  border: '1px solid rgba(245, 158, 11, 0.35)',
                }}
              >
                <AlertTriangle size={11} />
                {briefing.conflicts.length} Needs Approval
              </span>
            )}
            <button
              type="button"
              onClick={() => void loadBoard()}
              className="p-1.5 rounded-lg oj-glass text-slate-300 hover:text-white cursor-pointer"
              aria-label="Refresh whiteboard"
            >
              <RefreshCw size={13} />
            </button>
          </div>
        </header>

        <main className="px-4 md:px-8 pt-5 max-w-6xl w-full mx-auto space-y-6">
          {error && (
            <div className="oj-glass-rose rounded-xl px-4 py-3 text-sm text-rose-200 flex items-center gap-2">
              <AlertTriangle size={16} className="text-rose-400 shrink-0" />
              {error}
            </div>
          )}

          {tab !== 'board' && lastRoute && (
            <div
              className="rounded-xl px-4 py-2.5 font-mono text-[11px] tracking-wide flex items-center justify-between gap-3"
              style={{
                background:
                  lastRoute.route === 'needs_confirm'
                    ? 'rgba(120, 53, 15, 0.25)'
                    : 'rgba(15, 23, 42, 0.72)',
                border: `1px solid ${
                  lastRoute.route === 'needs_confirm'
                    ? 'rgba(245, 158, 11, 0.4)'
                    : lastRoute.route === 'deterministic'
                      ? 'rgba(52, 211, 153, 0.35)'
                      : 'rgba(56, 189, 248, 0.3)'
                }`,
                color:
                  lastRoute.route === 'needs_confirm'
                    ? '#fbbf24'
                    : lastRoute.route === 'deterministic'
                      ? '#34d399'
                      : '#7dd3fc',
              }}
            >
              <span>
                {lastTranscript ? `“${lastTranscript}” → ` : ''}
                {lastRoute.message}
              </span>
              <button
                type="button"
                onClick={() => setLastRoute(null)}
                className="text-slate-400 hover:text-slate-100 cursor-pointer shrink-0"
                aria-label="Dismiss command readout"
              >
                <X size={13} />
              </button>
            </div>
          )}

          {tab === 'board' && (
            <>
              {/* CENTER HERO — Voice-First Command Core */}
              <section className="flex flex-col items-center text-center pt-1 pb-1 gap-3.5">
                <div className="relative flex items-center justify-center w-36 h-36 md:w-44 md:h-44">
                  {/* Ambient rings */}
                  {voiceState !== 'muted' && (
                    <>
                      <span
                        className="absolute inset-0 rounded-full oj-ring-pulse-slow pointer-events-none"
                        style={{ border: `1px solid ${orbColor}` }}
                      />
                      <span
                        className="absolute inset-3 rounded-full oj-ring-pulse pointer-events-none"
                        style={{ border: `1px solid ${orbColor}` }}
                      />
                    </>
                  )}
                  <span
                    className="absolute inset-6 rounded-full pointer-events-none"
                    style={{
                      background: `radial-gradient(circle, ${
                        voiceState === 'muted'
                          ? 'rgba(251,113,133,0.12)'
                          : 'rgba(56,189,248,0.16)'
                      } 0%, transparent 70%)`,
                      border: `1px solid ${
                        voiceState === 'muted'
                          ? 'rgba(251,113,133,0.35)'
                          : 'rgba(56,189,248,0.35)'
                      }`,
                    }}
                  />
                  <button
                    type="button"
                    onClick={() => void handleVoiceToggle()}
                    aria-label={voiceState === 'listening' ? 'Stop listening' : 'Tap to speak'}
                    className={`relative z-10 w-20 h-20 md:w-22 md:h-22 rounded-full flex items-center justify-center transition-transform active:scale-95 cursor-pointer ${
                      voiceState === 'listening'
                        ? 'oj-listen-pulse'
                        : voiceState === 'muted'
                          ? ''
                          : 'oj-orb-breathe'
                    }`}
                    style={{
                      background:
                        voiceState === 'muted'
                          ? 'rgba(42, 16, 24, 0.9)'
                          : 'linear-gradient(145deg, rgba(22, 44, 68, 0.92), rgba(10, 22, 36, 0.95))',
                      border: `1px solid ${orbColor}`,
                      color: orbColor,
                      boxShadow:
                        voiceState === 'muted'
                          ? 'none'
                          : '0 0 36px rgba(56, 189, 248, 0.22)',
                    }}
                  >
                    {voiceState === 'muted' ? <MicOff size={28} /> : <Mic size={28} />}
                  </button>
                </div>

                <div className="space-y-2.5">
                  <h2 className="text-lg md:text-xl font-medium tracking-tight text-slate-100">
                    {voiceState === 'ready' ? (
                      <>
                        Tap to Speak<span className="hidden sm:inline"> · or Hold Space</span>
                      </>
                    ) : (
                      orbSubtext
                    )}
                  </h2>
                  <div className="flex flex-wrap items-center justify-center gap-2">
                    <button
                      type="button"
                      onClick={handleToggleMute}
                      className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-full text-xs font-medium transition-colors cursor-pointer"
                      style={{
                        background:
                          voiceState === 'muted'
                            ? 'rgba(251, 113, 133, 0.16)'
                            : 'rgba(17, 24, 39, 0.72)',
                        border: `1px solid ${
                          voiceState === 'muted'
                            ? 'rgba(251, 113, 133, 0.45)'
                            : 'rgba(148, 163, 184, 0.2)'
                        }`,
                        color: voiceState === 'muted' ? '#fda4af' : '#cbd5e1',
                      }}
                    >
                      {voiceState === 'muted' ? <Mic size={13} /> : <MicOff size={13} />}
                      {voiceState === 'muted' ? 'Unmute Mic' : 'Mute Mic'}
                    </button>
                    <button
                      type="button"
                      onClick={() => setAutoPause((v) => !v)}
                      className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-full text-xs font-medium transition-colors cursor-pointer"
                      style={{
                        background: autoPause
                          ? 'rgba(56, 189, 248, 0.12)'
                          : 'rgba(17, 24, 39, 0.72)',
                        border: `1px solid ${
                          autoPause
                            ? 'rgba(56, 189, 248, 0.35)'
                            : 'rgba(148, 163, 184, 0.2)'
                        }`,
                        color: autoPause ? '#7dd3fc' : '#94a3b8',
                      }}
                    >
                      <Pause size={12} />
                      Lecture/Call Auto-Pause: {autoPause ? 'ON' : 'OFF'}
                    </button>
                  </div>

                  {lastRoute && (
                    <p
                      className="font-mono text-[11px] tracking-wide"
                      style={{
                        color:
                          lastRoute.route === 'needs_confirm'
                            ? '#fbbf24'
                            : lastRoute.route === 'deterministic'
                              ? '#34d399'
                              : '#7dd3fc',
                      }}
                    >
                      {lastTranscript ? `“${lastTranscript}” → ` : ''}
                      {lastRoute.message}
                    </p>
                  )}
                </div>

                {/* Frosted Command / Quick-Add Bar */}
                <form
                  onSubmit={handleCommandSubmit}
                  className="oj-glass w-full max-w-2xl rounded-2xl p-2 flex flex-wrap items-center gap-2 mt-1"
                >
                  <Terminal size={16} className="text-sky-400 ml-2 shrink-0 hidden sm:block" />
                  <input
                    id="jarvis-command-input"
                    name="command"
                    value={newTitle}
                    onChange={(e) => setNewTitle(e.target.value)}
                    placeholder="Speak or type a task, deadline, or command…"
                    className="flex-1 min-w-[180px] bg-transparent px-2 py-2 text-sm md:text-base text-slate-100 placeholder:text-slate-500 outline-none"
                  />
                  <div className="flex items-center gap-1 pr-0.5">
                    {(['urgent', 'high', 'normal', 'low'] as const).map((p) => {
                      const active = newPriority === p;
                      return (
                        <button
                          key={p}
                          type="button"
                          onClick={() => setNewPriority(p)}
                          className="hidden sm:inline-flex px-2 py-1 rounded-lg text-[11px] capitalize font-medium cursor-pointer transition-colors"
                          style={{
                            background: active ? 'rgba(56, 189, 248, 0.16)' : 'transparent',
                            color: active ? '#8ed5ff' : '#94a3b8',
                            border: active
                              ? '1px solid rgba(56, 189, 248, 0.4)'
                              : '1px solid transparent',
                          }}
                        >
                          {p}
                        </button>
                      );
                    })}
                    <select
                      id="jarvis-priority-select"
                      name="priority"
                      value={newPriority}
                      onChange={(e) => setNewPriority(e.target.value as typeof newPriority)}
                      className="sm:hidden bg-slate-900/70 text-slate-200 text-xs px-2 py-1.5 rounded-lg border border-slate-700/60"
                    >
                      <option value="urgent">Urgent</option>
                      <option value="high">High</option>
                      <option value="normal">Normal</option>
                      <option value="low">Low</option>
                    </select>
                    <button
                      type="submit"
                      className="ml-1 px-3.5 py-2 rounded-xl text-xs font-medium flex items-center gap-1 cursor-pointer transition-colors"
                      style={{
                        background: 'rgba(56, 189, 248, 0.16)',
                        border: '1px solid rgba(56, 189, 248, 0.5)',
                        color: '#f8fafc',
                      }}
                    >
                      <Plus size={14} /> Add
                    </button>
                  </div>
                </form>
              </section>

              {/* MAIN WHITEBOARD GRID */}
              <div className={`grid gap-6 ${hasSidebar ? 'lg:grid-cols-3' : 'grid-cols-1'}`}>
                <section className={`${hasSidebar ? 'lg:col-span-2' : ''} space-y-3`}>
                  <div className="flex items-center justify-between px-1">
                    <h2 className="text-lg font-medium tracking-tight text-slate-100">
                      Today&apos;s Agenda &amp; Deadlines
                    </h2>
                    <span className="font-mono text-[11px] text-slate-400">
                      {tasks.length} active
                    </span>
                  </div>

                  {loading ? (
                    <div className="oj-glass rounded-2xl p-6 text-sm text-slate-400">
                      Loading local whiteboard…
                    </div>
                  ) : tasks.length === 0 ? (
                    <div className="oj-glass rounded-2xl p-8 text-center space-y-2">
                      <p className="text-base text-slate-200 font-medium">
                        Clear whiteboard — nothing urgent queued right now.
                      </p>
                      <p className="text-xs text-slate-400 font-mono">
                        Try typing &ldquo;check attendance for sem 4&rdquo; or adding your next deadline above.
                      </p>
                    </div>
                  ) : (
                    <div className="oj-glass rounded-2xl divide-y divide-slate-400/10 overflow-hidden">
                      {tasks.map((t) => {
                        const meta = PRIORITY_META[t.priority] ?? PRIORITY_META.normal;
                        return (
                          <div
                            key={t.id}
                            className="p-4 md:p-5 flex flex-wrap items-center justify-between gap-3 hover:bg-white/[0.025] transition-colors"
                          >
                            <div className="flex items-start gap-3.5 min-w-0 flex-1">
                              <span
                                className="w-2.5 h-2.5 rounded-full mt-2 shrink-0"
                                style={{ background: meta.dot }}
                              />
                              <div className="min-w-0 space-y-1.5">
                                <div className="text-base md:text-lg font-medium text-slate-100 leading-snug">
                                  {t.title}
                                </div>
                                {t.needs_review && (
                                  <div
                                    className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-medium"
                                    style={{
                                      background: 'rgba(245, 158, 11, 0.14)',
                                      color: '#fbbf24',
                                      border: '1px solid rgba(245, 158, 11, 0.3)',
                                    }}
                                  >
                                    <span className="w-1.5 h-1.5 rounded-full bg-amber-400" />
                                    Postponed {t.postpone_count}× — still relevant?
                                  </div>
                                )}
                                <div className="flex flex-wrap items-center gap-2 font-mono text-[11px]">
                                  <span style={{ color: meta.color }}>{meta.label}</span>
                                  {t.due_at_utc && (
                                    <span className="text-slate-400">
                                      · Due {t.due_at_utc.slice(0, 16).replace('T', ' ')} UTC
                                    </span>
                                  )}
                                  {t.area && (
                                    <span className="px-2 py-0.5 rounded-full bg-slate-800/70 text-slate-300 border border-slate-600/30 capitalize">
                                      {t.area}
                                    </span>
                                  )}
                                </div>
                              </div>
                            </div>
                            <div className="flex items-center gap-2 w-full sm:w-auto justify-end">
                              <button
                                type="button"
                                onClick={() => void handlePostpone(t.id)}
                                className="flex-1 sm:flex-none px-3 py-1.5 rounded-lg text-xs font-mono text-slate-300 hover:text-white cursor-pointer flex items-center justify-center gap-1"
                                style={{
                                  background: 'rgba(30, 41, 59, 0.6)',
                                  border: '1px solid rgba(148, 163, 184, 0.18)',
                                }}
                              >
                                <Clock size={12} /> +1d
                              </button>
                              <button
                                type="button"
                                onClick={() => void handleDone(t.id)}
                                className="flex-1 sm:flex-none px-3.5 py-1.5 rounded-lg text-xs font-medium cursor-pointer flex items-center justify-center gap-1"
                                style={{
                                  background: 'rgba(52, 211, 153, 0.14)',
                                  border: '1px solid rgba(52, 211, 153, 0.42)',
                                  color: '#6ee7b7',
                                }}
                              >
                                <Check size={13} /> Done
                              </button>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </section>

                {/* Contextual Right Rail — ONLY rendered when populated */}
                {hasSidebar && briefing && (
                  <aside className="space-y-4">
                    <div className="flex items-center justify-between px-1 font-mono text-[10px] uppercase tracking-widest text-slate-400">
                      <span>Contextual Rail · Active</span>
                      <span>Appears when populated</span>
                    </div>

                    {briefing.events.length > 0 && (
                      <div className="oj-glass rounded-2xl p-5 space-y-3">
                        <div className="flex items-center justify-between">
                          <h3 className="text-base font-medium text-slate-100">Meetings Today</h3>
                          <Calendar size={15} className="text-slate-400" />
                        </div>
                        <ul className="divide-y divide-slate-400/10 text-sm">
                          {briefing.events.map((ev) => (
                            <li key={ev.id} className="py-2.5 flex items-center justify-between gap-2">
                              <div className="flex items-center gap-2.5 min-w-0">
                                <span className="font-mono text-xs text-sky-300 shrink-0">
                                  {ev.all_day ? 'All day' : ev.start.slice(11, 16)}
                                </span>
                                <span className="text-slate-200 truncate">{ev.title}</span>
                              </div>
                              {ev.protected && (
                                <span
                                  className="font-mono text-[10px] px-2 py-0.5 rounded-full shrink-0"
                                  style={{
                                    background: 'rgba(52, 211, 153, 0.12)',
                                    color: '#34d399',
                                    border: '1px solid rgba(52, 211, 153, 0.3)',
                                  }}
                                >
                                  Protected
                                </span>
                              )}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}

                    {briefing.conflicts.length > 0 && (
                      <div className="oj-glass-amber rounded-2xl p-5 space-y-3">
                        <div className="flex items-center gap-2 text-amber-300 font-mono text-[11px] uppercase tracking-wider">
                          <span className="w-2 h-2 rounded-full bg-amber-400" />
                          Schedule Conflict · Needs Approval
                        </div>
                        {briefing.conflicts.map((c, idx) => (
                          <div key={idx} className="space-y-2.5">
                            <p className="text-sm text-slate-100">
                              {c.event_a.title} overlaps {c.event_b.title}
                            </p>
                            <div className="flex flex-wrap gap-1.5">
                              {c.options.map((o) => (
                                <span
                                  key={o.id}
                                  className="px-2.5 py-1 rounded-lg text-[11px] font-medium"
                                  style={{
                                    background:
                                      o.id === 'move_b'
                                        ? 'rgba(245, 158, 11, 0.22)'
                                        : 'rgba(30, 41, 59, 0.7)',
                                    border: '1px solid rgba(245, 158, 11, 0.35)',
                                    color: '#fde68a',
                                  }}
                                >
                                  {o.label}
                                </span>
                              ))}
                            </div>
                          </div>
                        ))}
                      </div>
                    )}

                    {briefing.due_reminders.length > 0 && (
                      <div className="oj-glass rounded-2xl p-5 space-y-3">
                        <div className="flex items-center justify-between">
                          <h3 className="text-base font-medium text-slate-100">Due Reminders</h3>
                          <span className="font-mono text-[10px] text-emerald-400 flex items-center gap-1">
                            <Smartphone size={12} /> Android
                          </span>
                        </div>
                        {briefing.due_reminders.map((r) => (
                          <div key={r.id} className="space-y-2">
                            <p className="text-sm text-slate-300">
                              <span className="font-mono text-[10px] uppercase text-sky-300 mr-1.5">
                                [{r.priority}]
                              </span>
                              {r.message}
                            </p>
                          </div>
                        ))}
                      </div>
                    )}

                    {briefing.recent_failures.length > 0 && (
                      <div className="oj-glass-rose rounded-2xl p-5 space-y-2">
                        <div className="flex items-center gap-2 text-rose-300 font-mono text-[11px] uppercase tracking-wider">
                          <AlertTriangle size={13} /> Recent Failures
                        </div>
                        <ul className="space-y-1.5 text-xs text-rose-200 font-mono">
                          {briefing.recent_failures.map((f, idx) => (
                            <li key={idx}>
                              {f.action}: {f.error}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </aside>
                )}
              </div>
            </>
          )}

          {tab === 'playbooks' && (
            <section className="oj-glass rounded-2xl p-6 space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-xl font-medium text-slate-100">Saved Browser Playbooks</h2>
                <span className="font-mono text-[11px] text-emerald-400">
                  Per-profile Chromium · Zero-exposure vault login
                </span>
              </div>
              {playbooks.length === 0 ? (
                <div className="text-sm text-slate-400 space-y-2">
                  <p>No active playbooks yet.</p>
                  <p className="font-mono text-xs text-slate-500">
                    Copy templates from <code>configs/openjarvis/playbooks/</code> (attendance, TPO, VOLP) into{' '}
                    <code>%USERPROFILE%\.openjarvis\playbooks\</code> and fill your portal selectors once.
                  </p>
                </div>
              ) : (
                <ul className="grid sm:grid-cols-2 gap-3">
                  {playbooks.map((p) => (
                    <li
                      key={p}
                      className="rounded-xl p-4 font-mono text-sm text-sky-200"
                      style={{
                        background: 'rgba(15, 23, 42, 0.6)',
                        border: '1px solid rgba(56, 189, 248, 0.25)',
                      }}
                    >
                      {p}
                    </li>
                  ))}
                </ul>
              )}
            </section>
          )}

          {tab === 'audit' && (
            <section className="oj-glass rounded-2xl p-6 space-y-4">
              {audit ? (
                <>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h2 className="text-xl font-medium text-slate-100">Weekly Audit Report</h2>
                    <span
                      className="font-mono text-[11px] px-2.5 py-1 rounded-full"
                      style={{
                        background: audit.chain_verified
                          ? 'rgba(52, 211, 153, 0.14)'
                          : 'rgba(251, 113, 133, 0.14)',
                        color: audit.chain_verified ? '#34d399' : '#fb7185',
                        border: `1px solid ${
                          audit.chain_verified
                            ? 'rgba(52, 211, 153, 0.35)'
                            : 'rgba(251, 113, 133, 0.35)'
                        }`,
                      }}
                    >
                      Hash Chain: {audit.chain_verified ? 'VERIFIED' : 'TAMPERED'}
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-4 font-mono text-xs text-slate-400">
                    <span>Events: {audit.total_events}</span>
                    <span>Failures: {audit.failure_count}</span>
                  </div>
                  <pre className="whitespace-pre-wrap text-sm text-slate-300 font-mono leading-relaxed bg-slate-950/50 rounded-xl p-4 border border-slate-800/80">
                    {audit.markdown}
                  </pre>
                </>
              ) : (
                <p className="text-sm text-slate-400">Loading audit report…</p>
              )}
            </section>
          )}

          {tab === 'security' && status && (
            <section className="oj-glass rounded-2xl p-6 space-y-4">
              <div className="flex items-center gap-2">
                <ShieldCheck size={20} className="text-emerald-400" />
                <h2 className="text-xl font-medium text-slate-100">Local Security &amp; Hardware</h2>
              </div>
              <div className="grid sm:grid-cols-2 gap-3 font-mono text-xs">
                {[
                  ['Inference Engine', `${status.engine} · ${status.model}`],
                  ['Context Window', `JARVIS_NUM_CTX = ${status.num_ctx}`],
                  ['Voice Split', `${status.voice.device} / ${status.voice.compute_type} (${status.voice.vram_mib} MiB VRAM)`],
                  ['Vault Initialized', String(status.vault.initialized)],
                  ['Unlock Providers', status.vault.unlock_providers.join(', ')],
                  ['Windows Hello', status.vault.windows_hello],
                  ['TOTP Enrolled', String(status.vault.totp_enabled)],
                  ['Risky TOTP Step-Up', String(status.vault.risky_totp_stepup)],
                ].map(([label, value]) => (
                  <div
                    key={label}
                    className="rounded-xl p-3.5"
                    style={{
                      background: 'rgba(15, 23, 42, 0.55)',
                      border: '1px solid rgba(148, 163, 184, 0.14)',
                    }}
                  >
                    <div className="text-slate-400 text-[10px] uppercase tracking-wider mb-1">
                      {label}
                    </div>
                    <div className="text-slate-100 text-sm">{value}</div>
                  </div>
                ))}
              </div>
            </section>
          )}
        </main>
      </div>

      {/* Mobile Bottom Dock — opaque frosted surface matching Obsidian HUD */}
      <div
        className="md:hidden fixed bottom-0 left-0 right-0 z-30 px-3 pt-2.5 pb-3 space-y-2"
        style={{
          background: 'rgba(7, 10, 16, 0.94)',
          backdropFilter: 'blur(20px)',
          WebkitBackdropFilter: 'blur(20px)',
          borderTop: '1px solid rgba(148, 163, 184, 0.14)',
        }}
      >
        <div className="flex items-center justify-between gap-2 px-1">
          <button
            type="button"
            onClick={() => void handleVoiceToggle()}
            className="flex-1 flex items-center gap-3 px-3 py-2 rounded-2xl cursor-pointer"
            style={{
              background: 'rgba(15, 23, 42, 0.92)',
              border: `1px solid ${voiceState === 'muted' ? 'rgba(251,113,133,0.4)' : 'rgba(56,189,248,0.4)'}`,
            }}
          >
            <span
              className="w-9 h-9 rounded-full flex items-center justify-center shrink-0"
              style={{
                background: 'rgba(56, 189, 248, 0.16)',
                color: orbColor,
              }}
            >
              {voiceState === 'muted' ? <MicOff size={18} /> : <AudioWaveform size={18} />}
            </span>
            <div className="text-left min-w-0">
              <div className="text-sm font-medium text-slate-100 truncate">
                {voiceState === 'listening' ? 'Listening Locally…' : voiceState === 'muted' ? 'Mic Muted' : 'Tap to Speak'}
              </div>
              <div className="font-mono text-[10px] text-slate-400">
                LOCAL WHISPER · {voiceState === 'muted' ? 'MUTED' : 'READY'}
              </div>
            </div>
          </button>
          <button
            type="button"
            onClick={handleToggleMute}
            className="w-11 h-11 rounded-2xl flex items-center justify-center cursor-pointer shrink-0"
            style={{
              background: voiceState === 'muted' ? 'rgba(251,113,133,0.18)' : 'rgba(30,41,59,0.9)',
              border: '1px solid rgba(148,163,184,0.22)',
              color: voiceState === 'muted' ? '#fb7185' : '#cbd5e1',
            }}
            aria-label={voiceState === 'muted' ? 'Unmute mic' : 'Mute mic'}
          >
            {voiceState === 'muted' ? <Mic size={18} /> : <MicOff size={18} />}
          </button>
        </div>

        <nav className="grid grid-cols-4 gap-1" aria-label="Mobile Navigation">
          {[
            { label: 'Board', icon: LayoutGrid, active: tab === 'board', onClick: () => setTab('board') },
            { label: 'Chat', icon: MessageSquare, active: false, onClick: () => navigate('/chat') },
            { label: 'Playbooks', icon: BookOpen, active: tab === 'playbooks', onClick: () => setTab('playbooks') },
            { label: 'Security', icon: Shield, active: tab === 'security', onClick: () => setTab('security') },
          ].map(({ label, icon: Icon, active, onClick }) => (
            <button
              key={label}
              type="button"
              onClick={onClick}
              className="flex flex-col items-center justify-center gap-0.5 py-1.5 rounded-xl text-[11px] font-medium cursor-pointer transition-colors"
              style={{
                background: active ? 'rgba(56, 189, 248, 0.14)' : 'transparent',
                color: active ? '#8ed5ff' : '#94a3b8',
                border: active ? '1px solid rgba(56, 189, 248, 0.36)' : '1px solid transparent',
              }}
            >
              <Icon size={16} />
              <span>{label}</span>
            </button>
          ))}
        </nav>
      </div>
    </div>
  );
}
