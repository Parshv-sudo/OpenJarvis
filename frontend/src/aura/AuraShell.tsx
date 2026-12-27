import { useEffect, useMemo, useState } from 'react';
import {
  Activity,
  AudioWaveform,
  Bell,
  Brain,
  Calendar,
  CheckSquare,
  ChevronRight,
  FolderKanban,
  Home,
  Inbox,
  Menu,
  MessageSquare,
  Plug,
  RefreshCw,
  Settings,
  Sparkles,
  Wifi,
  X,
} from 'lucide-react';
import { useAura } from './auraStore';
import { ApprovalModal, AuraCard, PriorityBadge, StatusPill } from './components/UiPrimitives';
import type { AuraView } from './types';

const NAV_ITEMS: Array<{ id: AuraView; label: string; icon: typeof Home }> = [
  { id: 'overview', label: 'Overview', icon: Home },
  { id: 'assistant', label: 'Assistant', icon: MessageSquare },
  { id: 'agenda', label: 'Agenda', icon: Calendar },
  { id: 'tasks', label: 'Tasks', icon: CheckSquare },
  { id: 'projects', label: 'Projects', icon: FolderKanban },
  { id: 'inbox', label: 'Inbox', icon: Inbox },
  { id: 'intelligence', label: 'Intelligence', icon: Sparkles },
  { id: 'memory', label: 'Memory', icon: Brain },
  { id: 'audit', label: 'Activity Log', icon: Activity },
  { id: 'integrations', label: 'Integrations', icon: Plug },
  { id: 'settings', label: 'Settings', icon: Settings },
];

function greetingForHour(h: number): string {
  if (h < 5) return 'Quiet night';
  if (h < 12) return 'Good morning';
  if (h < 17) return 'Good afternoon';
  return 'Good evening';
}

function AuraBrandMark() {
  const heights = [10, 18, 26, 16, 22, 12];
  return (
    <div className="flex items-center gap-[2.5px] h-7 w-7 justify-center" aria-hidden="true">
      {heights.map((h, i) => (
        <span
          key={i}
          className="w-[2.5px] rounded-full"
          style={{
            height: `${h}px`,
            background: i < 3 ? '#38bdf8' : i === 3 ? '#6366f1' : '#a855f7',
          }}
        />
      ))}
    </div>
  );
}

function RightContextPanel({ onNavigate }: { onNavigate: (v: AuraView) => void }) {
  const { events, conflicts, tasks, auditEntries, status, demoMode } = useAura();

  const upcomingEvents = useMemo(
    () => events.filter((e) => e.status !== 'completed').slice(0, 3),
    [events],
  );
  const priorityTasks = useMemo(
    () =>
      tasks
        .filter((t) => t.status !== 'done' && (t.priority === 'urgent' || t.priority === 'high' || t.needs_review))
        .slice(0, 3),
    [tasks],
  );
  const recentActivity = useMemo(() => auditEntries.slice(0, 4), [auditEntries]);

  return (
    <aside className="w-full xl:w-[292px] 2xl:w-[310px] shrink-0 space-y-4">
      {upcomingEvents.length > 0 && (
        <AuraCard className="p-4 space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-[13px] font-medium text-slate-200">Upcoming Events</span>
            {conflicts.some((c) => !c.resolvedOption) && (
              <StatusPill label="Conflict" tone="amber" dot />
            )}
          </div>
          <div className="space-y-2.5">
            {upcomingEvents.map((ev, idx) => (
              <button
                key={ev.id}
                type="button"
                onClick={() => onNavigate('agenda')}
                className="w-full text-left flex items-start justify-between gap-3 rounded-xl px-2.5 py-2 hover:bg-white/[0.03] transition-colors cursor-pointer"
              >
                <div className="flex-1 min-w-0">
                  <div className="text-[12.5px] font-medium text-slate-100 truncate">{ev.title}</div>
                  <div className="text-[11px] text-slate-400 mt-0.5">
                    {ev.all_day ? 'All day · Protected' : `${ev.start} – ${ev.end}`}
                  </div>
                </div>
                <span className="text-[10px] font-mono text-sky-300 shrink-0 mt-0.5 pl-1">
                  {ev.status === 'current' ? 'Now' : idx === 0 ? 'Next' : `${ev.durationMin}m`}
                </span>
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={() => onNavigate('agenda')}
            className="w-full flex items-center justify-between text-[11.5px] text-slate-400 hover:text-sky-300 pt-1 border-t border-slate-400/10 cursor-pointer"
          >
            <span>Open agenda</span>
            <ChevronRight size={13} />
          </button>
        </AuraCard>
      )}

      {priorityTasks.length > 0 && (
        <AuraCard className="p-4 space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-[13px] font-medium text-slate-200">Priority Tasks</span>
            <span className="text-[11px] font-mono text-slate-400">{priorityTasks.length}</span>
          </div>
          <div className="space-y-2.5">
            {priorityTasks.map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => onNavigate('tasks')}
                className="w-full text-left rounded-xl px-2.5 py-2 hover:bg-white/[0.03] transition-colors cursor-pointer space-y-1"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[12.5px] text-slate-100 truncate">{t.title}</span>
                  <PriorityBadge priority={t.priority} />
                </div>
                <div className="text-[11px] text-slate-400">
                  {t.needs_review ? `Postponed ${t.postpone_count}× — still relevant?` : t.dueLabel ?? 'Active'}
                </div>
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={() => onNavigate('tasks')}
            className="w-full flex items-center justify-between text-[11.5px] text-slate-400 hover:text-sky-300 pt-1 border-t border-slate-400/10 cursor-pointer"
          >
            <span>View all tasks</span>
            <ChevronRight size={13} />
          </button>
        </AuraCard>
      )}

      {recentActivity.length > 0 && (
        <AuraCard className="p-4 space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-[13px] font-medium text-slate-200">Recent Activity</span>
            <button
              type="button"
              onClick={() => onNavigate('audit')}
              className="text-[11px] text-sky-300 hover:text-sky-200 cursor-pointer"
            >
              Log
            </button>
          </div>
          <div className="space-y-2.5">
            {recentActivity.map((a) => (
              <div key={a.id} className="flex items-start justify-between gap-2 text-[11.5px]">
                <div className="min-w-0">
                  <div className="text-slate-200 truncate font-mono text-[11px]">{a.action}</div>
                  <div className="text-slate-500 text-[10.5px]">{a.timestamp}</div>
                </div>
                <StatusPill
                  label={a.status}
                  tone={a.status === 'ok' ? 'emerald' : a.status === 'failed' ? 'rose' : 'amber'}
                />
              </div>
            ))}
          </div>
        </AuraCard>
      )}

      <AuraCard className="p-4 space-y-2.5">
        <div className="flex items-center justify-between">
          <span className="text-[13px] font-medium text-slate-200">System Intelligence</span>
          <StatusPill label={status?.local_only === false ? 'Check' : 'Local'} tone="emerald" dot />
        </div>
        <div className="space-y-2 text-[11.5px]">
          <div className="flex items-center justify-between">
            <span className="text-slate-400">Local LLM</span>
            <span className="font-mono text-slate-200">{status?.model ?? 'qwen3.5:4b'}</span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-slate-400">Voice VRAM</span>
            <span className="font-mono text-emerald-300">{status?.voice.vram_mib ?? 0} MiB (CPU)</span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-slate-400">Windows Hello</span>
            <span className="font-mono text-sky-300">{status?.vault.windows_hello ?? 'Checking'}</span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-slate-400">Google Sync</span>
            <span className="text-slate-400">{demoMode ? 'Preview' : 'Setup pending'}</span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-slate-400">Android Link</span>
            <span className="text-slate-400">Tailscale ready</span>
          </div>
        </div>
      </AuraCard>
    </aside>
  );
}

export function AuraShell({
  activeView,
  onNavigate,
  children,
}: {
  activeView: AuraView;
  onNavigate: (v: AuraView) => void;
  children: React.ReactNode;
}) {
  const {
    demoMode,
    setDemoMode,
    status,
    toggleVoice,
    voiceState,
    notificationsCount,
    refreshAll,
    pendingApproval,
    closeApproval,
    toastBanner,
    dismissToast,
  } = useAura();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const voiceMonitoring = [
    'listening',
    'passive_listening',
    'active_conversation',
    'waiting_for_response',
  ].includes(voiceState);

  const dateLabel = useMemo(() => {
    try {
      return new Date().toLocaleDateString('en-GB', {
        weekday: 'long',
        day: 'numeric',
        month: 'short',
        year: 'numeric',
      });
    } catch {
      return '';
    }
  }, []);

  const greeting = useMemo(() => greetingForHour(new Date().getHours()), []);

  // Global Spacebar shortcut to activate voice when not typing
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const typing =
        target &&
        (['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName) || target.isContentEditable);
      if (e.code === 'Space' && !typing && !e.repeat && !pendingApproval) {
        e.preventDefault();
        void toggleVoice();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [pendingApproval, toggleVoice]);

  useEffect(() => {
    if (!toastBanner) return;
    const t = setTimeout(() => dismissToast(), 3800);
    return () => clearTimeout(t);
  }, [dismissToast, toastBanner]);

  const showRightPanel = activeView === 'overview';

  const headerMeta: Record<AuraView, { title: string; subtitle: string }> = {
    overview: {
      title: `${greeting}, Parshv.`,
      subtitle: `How can I help you today? · ${dateLabel}`,
    },
    assistant: {
      title: 'Assistant',
      subtitle: 'Voice-first conversation with local deterministic routing & Ollama qwen3.5:4b',
    },
    agenda: {
      title: 'Agenda',
      subtitle: 'Schedule timeline, Google Calendar sync, and explicit conflict resolution',
    },
    tasks: {
      title: 'Tasks',
      subtitle: 'Pending, recurring, overdue, and postponed commitments across projects',
    },
    projects: {
      title: 'Projects',
      subtitle: 'Ongoing goals, milestones, deadlines, and recent progress',
    },
    inbox: {
      title: 'Inbox',
      subtitle: 'Priority emails, extracted commitments, and approval-gated drafts',
    },
    intelligence: {
      title: 'Intelligence',
      subtitle: 'Observations, proactive recommendations, and suggested actions',
    },
    memory: {
      title: 'Memory',
      subtitle: 'Selective long-term preferences, patterns, and explicit approval history',
    },
    audit: {
      title: 'Activity Log',
      subtitle: 'SHA-256 hash-chained operational history and approval records',
    },
    integrations: {
      title: 'Integrations',
      subtitle: 'Google Workspace, Windows/Android sync, local AI, and browser playbooks',
    },
    settings: {
      title: 'Settings',
      subtitle: 'Privacy, local inference, Windows Hello vault, voice, and notification controls',
    },
  };

  const currentHeader = headerMeta[activeView];

  return (
    <div className="aura-canvas h-screen h-dvh w-full flex overflow-hidden">
      {/* Left Navigation Sidebar */}
      <aside
        className={`aura-sidebar fixed lg:static top-0 left-0 z-40 h-full w-[224px] shrink-0 flex flex-col justify-between px-3 py-4 transition-transform duration-200 ${
          drawerOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'
        }`}
      >
        <div className="flex flex-col gap-5 min-h-0 flex-1">
          {/* Brand */}
          <div className="flex items-center justify-between px-2">
            <button
              type="button"
              onClick={() => {
                onNavigate('overview');
                setDrawerOpen(false);
              }}
              className="flex items-center gap-2.5 cursor-pointer"
            >
              <AuraBrandMark />
              <span className="text-[19px] font-semibold tracking-tight text-slate-50">
                BayMax
              </span>
            </button>
            <button
              type="button"
              onClick={() => setDrawerOpen(false)}
              className="lg:hidden p-1 text-slate-400 hover:text-white cursor-pointer"
              aria-label="Close sidebar"
            >
              <X size={16} />
            </button>
          </div>

          {/* 11 Navigation Items */}
          <nav className="aura-scroll flex-1 overflow-y-auto space-y-0.5 pr-0.5" aria-label="Primary">
            {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
              const active = activeView === id;
              return (
                <button
                  key={id}
                  type="button"
                  onClick={() => {
                    onNavigate(id);
                    setDrawerOpen(false);
                  }}
                  className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-[13px] font-medium transition-all cursor-pointer text-left"
                  style={{
                    color: active ? '#f0f9ff' : '#94a3b8',
                    background: active
                      ? 'linear-gradient(90deg, rgba(56, 189, 248, 0.16), rgba(139, 92, 246, 0.08))'
                      : 'transparent',
                    borderLeft: active ? '2px solid #38bdf8' : '2px solid transparent',
                  }}
                >
                  <Icon
                    size={16}
                    style={{ color: active ? '#38bdf8' : '#7c8ba1' }}
                    strokeWidth={active ? 2 : 1.75}
                  />
                  <span className="truncate">{label}</span>
                </button>
              );
            })}
          </nav>
        </div>

        {/* Bottom User Profile & Local AI Status */}
        <div className="pt-3 mt-3 border-t border-slate-400/10">
          <div className="aura-surface rounded-xl p-3 space-y-2.5">
            <div className="flex items-center gap-2.5">
              <div
                className="w-8 h-8 rounded-full flex items-center justify-center text-xs font-semibold text-white shrink-0"
                style={{
                  background: 'linear-gradient(135deg, #0ea5e9, #8b5cf6)',
                }}
              >
                P
              </div>
              <div className="min-w-0">
                <div className="text-[12.5px] font-medium text-slate-100 truncate">Parshv</div>
                <div className="text-[10.5px] text-slate-400 font-mono truncate">
                  {status?.model ?? 'qwen3.5:4b'} · Local
                </div>
              </div>
            </div>
            <div className="flex items-center justify-between text-[10.5px] text-slate-400">
              <span className="inline-flex items-center gap-1.5 text-emerald-300">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
                Local Only
              </span>
              <span className="inline-flex items-center gap-1 text-slate-400">
                <Wifi size={11} />
                0 Cloud Keys
              </span>
            </div>
          </div>
        </div>
      </aside>

      {/* Mobile Drawer Scrim */}
      {drawerOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/65 lg:hidden"
          onClick={() => setDrawerOpen(false)}
        />
      )}

      {/* Main Content Area (Header + Center + Optional Right Panel) */}
      <div className="flex-1 flex flex-col min-w-0 h-full overflow-hidden">
        {/* Top Bar */}
        <header className="shrink-0 px-5 lg:px-8 pt-5 pb-3 flex items-center justify-between gap-4 border-b border-slate-400/[0.06]">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setDrawerOpen(true)}
              className="lg:hidden p-2 rounded-xl aura-surface text-slate-200 cursor-pointer shrink-0"
              aria-label="Open menu"
            >
              <Menu size={18} />
            </button>
            <div className="min-w-0">
              <h1 className="text-[22px] lg:text-[26px] font-semibold tracking-tight text-slate-50 leading-tight truncate">
                {currentHeader.title}
              </h1>
              <p className="text-xs text-slate-400 mt-0.5 truncate">{currentHeader.subtitle}</p>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={() => setDemoMode(!demoMode)}
              className="hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-full text-[11px] font-medium cursor-pointer transition-colors"
              style={{
                background: demoMode ? 'rgba(139, 92, 246, 0.16)' : 'rgba(15, 23, 42, 0.72)',
                border: `1px solid ${demoMode ? 'rgba(139, 92, 246, 0.4)' : 'rgba(148, 163, 184, 0.18)'}`,
                color: demoMode ? '#c4b5fd' : '#94a3b8',
              }}
              title="Toggle realistic preview data for unlinked connectors (Inbox, Projects, Memory, Agenda)"
            >
              <span
                className="w-1.5 h-1.5 rounded-full"
                style={{ background: demoMode ? '#a855f7' : '#64748b' }}
              />
              {demoMode ? 'Demo Data: ON' : 'Live Only'}
            </button>
            <button
              type="button"
              onClick={() => void refreshAll()}
              className="p-2 rounded-xl aura-surface text-slate-300 hover:text-white cursor-pointer"
              aria-label="Refresh local data"
            >
              <RefreshCw size={15} />
            </button>
            <button
              type="button"
              onClick={() => onNavigate('intelligence')}
              className="relative p-2 rounded-xl aura-surface text-slate-300 hover:text-white cursor-pointer"
              aria-label="Notifications and proactive insights"
            >
              <Bell size={15} />
              {notificationsCount > 0 && (
                <span className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-rose-400" />
              )}
            </button>
            <button
              type="button"
              onClick={() => void toggleVoice()}
              className="p-2 rounded-xl cursor-pointer transition-colors"
              style={{
                background:
                  voiceMonitoring
                    ? 'rgba(56, 189, 248, 0.2)'
                    : 'rgba(13, 19, 34, 0.78)',
                border: `1px solid ${
                  voiceMonitoring
                    ? 'rgba(56, 189, 248, 0.5)'
                    : 'rgba(148, 163, 184, 0.14)'
                }`,
                color: voiceState === 'muted' ? '#fb7185' : '#38bdf8',
              }}
              aria-label="Voice quick toggle"
            >
              <AudioWaveform size={15} />
            </button>
          </div>
        </header>

        {/* Scrollable Body */}
        <div className="aura-scroll flex-1 overflow-y-auto px-5 lg:px-8 py-5">
          {toastBanner && (
            <div className="mb-4 rounded-xl px-4 py-2.5 text-xs text-sky-100 flex items-center justify-between gap-2 aura-surface-elevated border-sky-400/30">
              <span>{toastBanner}</span>
              <button
                type="button"
                onClick={dismissToast}
                className="text-slate-400 hover:text-white cursor-pointer"
                aria-label="Dismiss message"
              >
                <X size={13} />
              </button>
            </div>
          )}

          <div
            className={`max-w-[1320px] mx-auto flex flex-col ${
              showRightPanel ? 'xl:flex-row' : ''
            } gap-6 pb-8`}
          >
            <main className="flex-1 min-w-0">{children}</main>
            {showRightPanel && <RightContextPanel onNavigate={onNavigate} />}
          </div>
        </div>
      </div>

      {/* Explicit Tier-3 Approval Dialog */}
      <ApprovalModal approval={pendingApproval} onResolve={closeApproval} />
    </div>
  );
}
