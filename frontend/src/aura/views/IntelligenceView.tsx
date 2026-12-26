import { AlertTriangle, CheckCircle2, Eye, Sparkles, Zap } from 'lucide-react';
import { useAura } from '../auraStore';
import { AuraCard, EmptyState, SectionHeader, StatusPill } from '../components/UiPrimitives';
import type { AuraView } from '../types';

export function IntelligenceView({ onNavigate }: { onNavigate: (v: AuraView) => void }) {
  const { insights, tasks, conflicts, updateInsightStatus, demoMode } = useAura();

  if (!demoMode && insights.length === 0) {
    return (
      <EmptyState
        icon={<Sparkles size={20} />}
        title="Proactive Intelligence is quiet"
        description="As deadlines, postponed tasks, and calendar overlaps accumulate, AURA separates Observations, Recommendations, and Suggested Actions here."
      />
    );
  }

  const groups: Array<{
    kind: 'observation' | 'recommendation' | 'action';
    label: string;
    subtitle: string;
    icon: typeof Eye;
  }> = [
    {
      kind: 'action',
      label: 'Actions Requiring Decision',
      subtitle: 'Explicit user confirmation required before anything changes',
      icon: Zap,
    },
    {
      kind: 'recommendation',
      label: 'Recommendations',
      subtitle: 'Schedule optimisation and postponed-task review suggestions',
      icon: Sparkles,
    },
    {
      kind: 'observation',
      label: 'Observations',
      subtitle: 'Detected patterns, deadlines, and protection status',
      icon: Eye,
    },
  ];

  const overdueCount = tasks.filter((t) => t.status === 'overdue').length;
  const postponedCount = tasks.filter((t) => t.needs_review).length;
  const openConflicts = conflicts.filter((c) => !c.resolvedOption).length;

  return (
    <div className="space-y-6">
      {/* Compact Workload Snapshot (restrained — no clutter!) */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {[
          { label: 'Active Tasks', value: tasks.filter((t) => t.status !== 'done').length, tone: 'text-sky-300' },
          { label: 'Overdue', value: overdueCount, tone: overdueCount > 0 ? 'text-rose-300' : 'text-emerald-300' },
          { label: 'Repeatedly Postponed', value: postponedCount, tone: postponedCount > 0 ? 'text-amber-300' : 'text-emerald-300' },
          { label: 'Open Conflicts', value: openConflicts, tone: openConflicts > 0 ? 'text-amber-300' : 'text-emerald-300' },
        ].map((stat) => (
          <AuraCard key={stat.label} className="p-4">
            <div className="text-[11px] text-slate-400">{stat.label}</div>
            <div className={`text-2xl font-semibold mt-1 font-mono ${stat.tone}`}>{stat.value}</div>
          </AuraCard>
        ))}
      </div>

      {/* Distinct Observations / Recommendations / Actions */}
      {groups.map(({ kind, label, subtitle, icon: Icon }) => {
        const items = insights.filter((i) => i.kind === kind);
        if (items.length === 0) return null;
        return (
          <section key={kind} className="space-y-3">
            <SectionHeader title={label} subtitle={subtitle} />
            <div className="grid md:grid-cols-2 gap-3">
              {items.map((ins) => (
                <AuraCard key={ins.id} className="p-4 flex flex-col justify-between gap-3">
                  <div className="space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-200">
                        <Icon size={14} className="text-sky-300" />
                        {kind.toUpperCase()}
                      </span>
                      <StatusPill
                        label={ins.status}
                        tone={ins.status === 'active' ? (ins.severity === 'urgent' ? 'amber' : 'cyan') : 'slate'}
                      />
                    </div>
                    <h3 className="text-sm font-medium text-slate-100">{ins.title}</h3>
                    <p className="text-xs text-slate-400 leading-relaxed">{ins.detail}</p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    {ins.linkedView && (
                      <button
                        type="button"
                        onClick={() => onNavigate(ins.linkedView!)}
                        className="px-3 py-1.5 rounded-lg text-xs font-medium text-sky-100 bg-sky-500/15 border border-sky-400/35 cursor-pointer"
                      >
                        {ins.actionLabel ?? 'Review'}
                      </button>
                    )}
                    {ins.status === 'active' && (
                      <>
                        <button
                          type="button"
                          onClick={() => updateInsightStatus(ins.id, 'scheduled')}
                          className="px-2.5 py-1.5 rounded-lg text-xs text-emerald-200 bg-emerald-500/10 border border-emerald-400/25 inline-flex items-center gap-1 cursor-pointer"
                        >
                          <CheckCircle2 size={12} /> Schedule
                        </button>
                        <button
                          type="button"
                          onClick={() => updateInsightStatus(ins.id, 'deferred')}
                          className="px-2.5 py-1.5 rounded-lg text-xs text-slate-300 bg-slate-800/70 cursor-pointer"
                        >
                          Defer
                        </button>
                        <button
                          type="button"
                          onClick={() => updateInsightStatus(ins.id, 'dismissed')}
                          className="px-2.5 py-1.5 rounded-lg text-xs text-slate-400 hover:text-slate-200 cursor-pointer"
                        >
                          Dismiss
                        </button>
                      </>
                    )}
                    {ins.severity === 'urgent' && ins.status === 'active' && (
                      <span className="ml-auto inline-flex items-center gap-1 text-[10.5px] text-amber-300">
                        <AlertTriangle size={12} /> Needs review
                      </span>
                    )}
                  </div>
                </AuraCard>
              ))}
            </div>
          </section>
        );
      })}
    </div>
  );
}
