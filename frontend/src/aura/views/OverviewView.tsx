import { FormEvent, useMemo, useState } from 'react';
import {
  ArrowRight,
  Calendar,
  CheckCircle2,
  Clock,
  FileText,
  Mail,
  Plus,
  Send,
  Sparkles,
  Zap,
} from 'lucide-react';
import { useAura } from '../auraStore';
import { AuraCard, PriorityBadge, SectionHeader, StatusPill } from '../components/UiPrimitives';
import { VoiceCore } from '../components/VoiceCore';
import type { AuraView } from '../types';

export function OverviewView({ onNavigate }: { onNavigate: (v: AuraView) => void }) {
  const {
    voiceState,
    voiceFeedback,
    voiceFeedbackKind,
    toggleVoice,
    toggleMute,
    interruptSpeaking,
    submitCommand,
    addTask,
    events,
    insights,
    updateInsightStatus,
    demoMode,
  } = useAura();

  const [input, setInput] = useState('');

  const todayAgenda = useMemo(() => {
    const today = new Date().toISOString().slice(0, 10);
    return events.filter((e) => e.date === today);
  }, [events]);

  const activeInsights = useMemo(
    () => insights.filter((i) => i.status === 'active').slice(0, 3),
    [insights],
  );

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const text = input.trim();
    if (!text) return;
    setInput('');
    const res = await submitCommand(text);
    if (res.intent === 'check_attendance' || res.intent === 'check_tpo' || res.intent === 'check_volp') {
      onNavigate('integrations');
    } else if (res.intent === 'deadlines' || res.intent === 'list_tasks') {
      onNavigate('tasks');
    }
  };

  const quickActions: Array<{
    label: string;
    icon: typeof Calendar;
    onClick: () => void;
  }> = [
    {
      label: 'Summarise my meetings',
      icon: FileText,
      onClick: () => {
        void submitCommand('daily briefing');
      },
    },
    {
      label: 'Draft a follow-up email',
      icon: Mail,
      onClick: () => onNavigate('inbox'),
    },
    {
      label: "What's on my calendar today?",
      icon: Calendar,
      onClick: () => onNavigate('agenda'),
    },
    {
      label: 'Show me my key insights',
      icon: Sparkles,
      onClick: () => onNavigate('intelligence'),
    },
    {
      label: 'Add a task',
      icon: Plus,
      onClick: () => {
        const title = input.trim();
        if (title) {
          setInput('');
          void addTask(title, 'normal');
        } else {
          onNavigate('tasks');
        }
      },
    },
    {
      label: 'Generate daily briefing',
      icon: Zap,
      onClick: () => {
        void submitCommand('morning briefing');
      },
    },
  ];

  return (
    <div className="space-y-6">
      {/* Primary Voice-First Centerpiece (Voxis visual signature) */}
      <section className="flex flex-col items-center pt-1 pb-2 gap-4">
        <VoiceCore
          state={voiceState}
          feedback={voiceFeedback}
          feedbackKind={voiceFeedbackKind}
          onToggleVoice={() => void toggleVoice()}
          onToggleMute={toggleMute}
          onInterrupt={interruptSpeaking}
        />

        {/* Text Input Alternative */}
        <form
          onSubmit={handleSubmit}
          className="aura-surface w-full max-w-xl rounded-2xl px-3 py-2 flex items-center gap-2 focus-within:border-sky-400/40 transition-colors"
        >
          <input
            id="aura-overview-input"
            name="aura-command"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask BayMax, run a command, or type a task..."
            className="flex-1 bg-transparent text-[13.5px] text-slate-100 placeholder:text-slate-500 outline-none px-1"
          />
          <button
            type="submit"
            className="px-3 py-1.5 rounded-xl text-xs font-medium text-white inline-flex items-center gap-1.5 cursor-pointer shrink-0"
            style={{
              background: 'linear-gradient(135deg, rgba(14,165,233,0.85), rgba(124,58,237,0.85))',
            }}
          >
            <Send size={12} />
            Send
          </button>
        </form>
      </section>

      {/* Quick Actions (exact 6 compact cards) */}
      <section className="space-y-3">
        <SectionHeader
          title="Quick Actions"
          subtitle="Instant voice or one-click workflows"
        />
        <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
          {quickActions.map(({ label, icon: Icon, onClick }) => (
            <button
              key={label}
              type="button"
              onClick={onClick}
              className="aura-surface rounded-2xl p-4 text-left flex flex-col justify-between gap-3 hover:border-sky-400/35 hover:bg-[#11192e]/90 transition-all cursor-pointer group"
            >
              <div className="w-8 h-8 rounded-lg flex items-center justify-center bg-slate-800/70 text-sky-300 group-hover:text-white group-hover:bg-sky-500/20 transition-colors">
                <Icon size={16} strokeWidth={1.75} />
              </div>
              <span className="text-[12.5px] font-medium text-slate-200 leading-snug">
                {label}
              </span>
            </button>
          ))}
        </div>
      </section>

      {/* Today's Agenda + AI Insights (shown when populated) */}
      {todayAgenda.length > 0 && (
        <section className="space-y-3">
          <SectionHeader
            title="Today's Agenda"
            subtitle={demoMode ? 'Preview timeline · Google Calendar sync pending' : 'Live local schedule'}
            action={
              <button
                type="button"
                onClick={() => onNavigate('agenda')}
                className="text-xs text-sky-300 hover:text-sky-200 inline-flex items-center gap-1 cursor-pointer"
              >
                Full calendar <ArrowRight size={12} />
              </button>
            }
          />
          <AuraCard className="divide-y divide-slate-400/10 overflow-hidden">
            {todayAgenda.map((ev) => {
              const highlight = ev.status === 'current';
              return (
                <div
                  key={ev.id}
                  className="px-4 py-3.5 flex flex-wrap items-center justify-between gap-3 transition-colors"
                  style={
                    highlight
                      ? {
                          background:
                            'linear-gradient(90deg, rgba(56,189,248,0.09), rgba(139,92,246,0.06))',
                          borderLeft: '2px solid #38bdf8',
                        }
                      : undefined
                  }
                >
                  <div className="flex items-center gap-3.5 min-w-0">
                    <div className="w-[92px] shrink-0 font-mono text-[11.5px] text-slate-300">
                      {ev.start} – {ev.end}
                    </div>
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span
                          className={`text-[13.5px] font-medium truncate ${
                            ev.status === 'completed' ? 'text-slate-400 line-through' : 'text-slate-100'
                          }`}
                        >
                          {ev.title}
                        </span>
                        {highlight && <StatusPill label="Current" tone="cyan" dot />}
                      </div>
                      <div className="flex items-center gap-2 text-[11px] text-slate-400 mt-0.5">
                        <span className="inline-flex items-center gap-1">
                          <Clock size={11} /> {ev.durationMin}m
                        </span>
                        {ev.location && <span>· {ev.location}</span>}
                      </div>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <PriorityBadge priority={ev.priority} />
                    {ev.status === 'completed' && (
                      <CheckCircle2 size={15} className="text-emerald-400" />
                    )}
                  </div>
                </div>
              );
            })}
          </AuraCard>
        </section>
      )}

      {activeInsights.length > 0 && (
        <section className="space-y-3">
          <SectionHeader
            title="AI Insights"
            subtitle="Proactive observations requiring your review"
            action={
              <button
                type="button"
                onClick={() => onNavigate('intelligence')}
                className="text-xs text-sky-300 hover:text-sky-200 inline-flex items-center gap-1 cursor-pointer"
              >
                Open Intelligence <ArrowRight size={12} />
              </button>
            }
          />
          <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-3">
            {activeInsights.map((ins) => (
              <AuraCard key={ins.id} className="p-4 flex flex-col justify-between gap-3">
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <StatusPill
                      label={ins.kind}
                      tone={ins.severity === 'urgent' ? 'amber' : ins.severity === 'warning' ? 'violet' : 'cyan'}
                    />
                  </div>
                  <h3 className="text-[13px] font-medium text-slate-100 leading-snug">
                    {ins.title}
                  </h3>
                  <p className="text-[11.5px] text-slate-400 leading-relaxed">{ins.detail}</p>
                </div>
                <div className="flex flex-wrap items-center gap-1.5 pt-1">
                  {ins.linkedView && (
                    <button
                      type="button"
                      onClick={() => onNavigate(ins.linkedView!)}
                      className="px-2.5 py-1 rounded-lg text-[11px] font-medium text-sky-200 bg-sky-500/15 border border-sky-400/30 cursor-pointer"
                    >
                      {ins.actionLabel ?? 'Review'}
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => updateInsightStatus(ins.id, 'deferred')}
                    className="px-2 py-1 rounded-lg text-[11px] text-slate-300 hover:text-white bg-slate-800/70 cursor-pointer"
                  >
                    Defer
                  </button>
                  <button
                    type="button"
                    onClick={() => updateInsightStatus(ins.id, 'dismissed')}
                    className="px-2 py-1 rounded-lg text-[11px] text-slate-400 hover:text-slate-200 cursor-pointer"
                  >
                    Dismiss
                  </button>
                </div>
              </AuraCard>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
