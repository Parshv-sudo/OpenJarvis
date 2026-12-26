import { CheckCircle2, Circle, FolderKanban } from 'lucide-react';
import { useAura } from '../auraStore';
import { AuraCard, EmptyState, StatusPill } from '../components/UiPrimitives';

export function ProjectsView() {
  const { projects, tasks, demoMode } = useAura();

  if (!demoMode && projects.length === 0) {
    return (
      <EmptyState
        icon={<FolderKanban size={20} />}
        title="No projects linked yet"
        description="Group tasks and milestones under projects to track progress. Toggle Demo Data in the header to preview the Projects screen."
      />
    );
  }

  return (
    <div className="grid lg:grid-cols-2 gap-4">
      {projects.map((p) => {
        const linkedTasks = tasks.filter((t) => t.project === p.name && t.status !== 'done');
        return (
          <AuraCard key={p.id} className="p-5 flex flex-col justify-between gap-4">
            <div className="space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <StatusPill label={p.category} tone="violet" />
                  <h2 className="text-base font-medium text-slate-100 mt-2">{p.name}</h2>
                  <p className="text-xs text-slate-400 mt-1 leading-relaxed">{p.description}</p>
                </div>
                <span className="font-mono text-xs text-sky-300">{p.deadlineLabel}</span>
              </div>

              {/* Progress */}
              <div className="space-y-1.5">
                <div className="flex items-center justify-between text-[11px] font-mono">
                  <span className="text-slate-400">Overall progress</span>
                  <span className="text-slate-100">{p.progress}%</span>
                </div>
                <div className="h-2 rounded-full bg-slate-900 overflow-hidden">
                  <div
                    className="h-full rounded-full"
                    style={{
                      width: `${p.progress}%`,
                      background: 'linear-gradient(90deg, #22d3ee, #3b82f6, #a855f7)',
                    }}
                  />
                </div>
              </div>

              {/* Milestones */}
              <div className="space-y-1.5 pt-1">
                <div className="text-[11px] font-medium text-slate-300 uppercase tracking-wider">
                  Milestones
                </div>
                <ul className="space-y-1.5">
                  {p.milestones.map((m) => (
                    <li key={m.id} className="flex items-center justify-between gap-2 text-xs">
                      <span className="flex items-center gap-2 min-w-0">
                        {m.done ? (
                          <CheckCircle2 size={14} className="text-emerald-400 shrink-0" />
                        ) : (
                          <Circle size={14} className="text-slate-500 shrink-0" />
                        )}
                        <span className={m.done ? 'text-slate-400 line-through truncate' : 'text-slate-200 truncate'}>
                          {m.title}
                        </span>
                      </span>
                      <span className="font-mono text-[10.5px] text-slate-400 shrink-0">{m.due}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>

            <div className="pt-3 border-t border-slate-400/10 flex flex-wrap items-center justify-between gap-2 text-[11px]">
              <span className="text-slate-400">
                {linkedTasks.length} active linked task{linkedTasks.length === 1 ? '' : 's'}
              </span>
              {p.recentActivity[0] && (
                <span className="text-sky-300/90 truncate max-w-[260px]">
                  {p.recentActivity[0].text} · {p.recentActivity[0].time}
                </span>
              )}
            </div>
          </AuraCard>
        );
      })}
    </div>
  );
}
