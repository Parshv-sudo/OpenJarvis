import { FormEvent, useMemo, useState } from 'react';
import { Check, CheckSquare, Clock, LayoutGrid, List, Plus, Repeat } from 'lucide-react';
import { useAura } from '../auraStore';
import { AuraCard, EmptyState, PriorityBadge, StatusPill } from '../components/UiPrimitives';
import type { AuraTask, PriorityLevel } from '../types';

type TaskFilter = 'all' | 'pending' | 'overdue' | 'recurring' | 'done';

export function TasksView() {
  const { tasks, addTask, completeTask, postponeTask } = useAura();
  const [filter, setFilter] = useState<TaskFilter>('all');
  const [layout, setLayout] = useState<'list' | 'board'>('list');
  const [title, setTitle] = useState('');
  const [priority, setPriority] = useState<PriorityLevel>('normal');

  const filtered = useMemo(() => {
    return tasks.filter((t) => {
      if (filter === 'all') return t.status !== 'done';
      if (filter === 'pending') return t.status === 'pending' || t.status === 'in_progress';
      if (filter === 'overdue') return t.status === 'overdue';
      if (filter === 'recurring') return Boolean(t.recurring);
      return t.status === 'done';
    });
  }, [filter, tasks]);

  const columns: Array<{ key: AuraTask['status']; label: string }> = [
    { key: 'overdue', label: 'Overdue' },
    { key: 'pending', label: 'Pending' },
    { key: 'in_progress', label: 'In Progress' },
    { key: 'done', label: 'Completed' },
  ];

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    const clean = title.trim();
    if (!clean) return;
    setTitle('');
    await addTask(clean, priority);
  };

  return (
    <div className="space-y-5">
      {/* Add Task Bar (saves directly to local tasks.db!) */}
      <form
        onSubmit={handleCreate}
        className="aura-surface rounded-2xl p-2.5 flex flex-wrap items-center gap-2"
      >
        <input
          id="aura-task-title"
          name="task-title"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="Add a task directly to local tasks.db..."
          className="flex-1 min-w-[200px] bg-transparent px-3 py-1.5 text-[13.5px] text-slate-100 placeholder:text-slate-500 outline-none"
        />
        <select
          id="aura-task-priority"
          name="task-priority"
          value={priority}
          onChange={(e) => setPriority(e.target.value as PriorityLevel)}
          className="rounded-xl bg-slate-900/80 border border-slate-600/30 px-2.5 py-1.5 text-xs text-slate-200"
        >
          <option value="urgent">Urgent</option>
          <option value="high">High</option>
          <option value="normal">Normal</option>
          <option value="low">Low</option>
        </select>
        <button
          type="submit"
          className="px-3.5 py-1.5 rounded-xl text-xs font-medium text-white inline-flex items-center gap-1 cursor-pointer"
          style={{ background: 'linear-gradient(135deg, #0ea5e9, #7c3aed)' }}
        >
          <Plus size={13} /> Add Task
        </button>
      </form>

      {/* Filters + View Switch */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1.5">
          {(
            [
              ['all', 'Active'],
              ['pending', 'Pending'],
              ['overdue', 'Overdue'],
              ['recurring', 'Recurring'],
              ['done', 'Completed'],
            ] as Array<[TaskFilter, string]>
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setFilter(id)}
              className="px-3 py-1.5 rounded-full text-xs font-medium cursor-pointer transition-colors"
              style={{
                background: filter === id ? 'rgba(56, 189, 248, 0.16)' : 'rgba(13, 19, 34, 0.7)',
                border: `1px solid ${filter === id ? 'rgba(56, 189, 248, 0.42)' : 'rgba(148, 163, 184, 0.14)'}`,
                color: filter === id ? '#e0f2fe' : '#94a3b8',
              }}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="inline-flex p-1 rounded-xl aura-surface">
          <button
            type="button"
            onClick={() => setLayout('list')}
            className="px-2.5 py-1 rounded-lg text-xs inline-flex items-center gap-1 cursor-pointer"
            style={{
              background: layout === 'list' ? 'rgba(56, 189, 248, 0.18)' : 'transparent',
              color: layout === 'list' ? '#e0f2fe' : '#94a3b8',
            }}
          >
            <List size={13} /> List
          </button>
          <button
            type="button"
            onClick={() => setLayout('board')}
            className="px-2.5 py-1 rounded-lg text-xs inline-flex items-center gap-1 cursor-pointer"
            style={{
              background: layout === 'board' ? 'rgba(56, 189, 248, 0.18)' : 'transparent',
              color: layout === 'board' ? '#e0f2fe' : '#94a3b8',
            }}
          >
            <LayoutGrid size={13} /> Board
          </button>
        </div>
      </div>

      {/* Empty State */}
      {layout === 'list' && filtered.length === 0 && (
        <EmptyState
          icon={<CheckSquare size={20} />}
          title="No tasks in this view"
          description="Add a task above to save directly to your encrypted-ready local tasks.db, or switch filters."
        />
      )}

      {/* List View */}
      {layout === 'list' && filtered.length > 0 && (
        <AuraCard className="divide-y divide-slate-400/10 overflow-hidden">
          {filtered.map((t) => (
            <div key={t.id} className="p-4 flex flex-wrap items-center justify-between gap-3">
              <div className="space-y-1.5 min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`text-sm font-medium ${
                      t.status === 'done' ? 'text-slate-400 line-through' : 'text-slate-100'
                    }`}
                  >
                    {t.title}
                  </span>
                  <PriorityBadge priority={t.priority} />
                  {t.isLive && <StatusPill label="Live DB" tone="emerald" />}
                  {t.status === 'overdue' && <StatusPill label="Overdue" tone="rose" />}
                  {t.recurring && (
                    <span className="inline-flex items-center gap-1 text-[10.5px] text-violet-300">
                      <Repeat size={11} /> {t.recurring}
                    </span>
                  )}
                  {t.needs_review && (
                    <StatusPill label={`Postponed ${t.postpone_count}× · Review`} tone="amber" dot />
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-3 text-[11.5px] text-slate-400">
                  <span>{t.dueLabel ?? (t.due_at_utc ? `Due ${t.due_at_utc.slice(0, 10)}` : 'No deadline')}</span>
                  {t.project && <span className="text-sky-300/90">{t.project}</span>}
                  <span className="capitalize">{t.area}</span>
                </div>

                {typeof t.progress === 'number' && t.progress > 0 && t.progress < 100 && (
                  <div className="max-w-xs h-1.5 rounded-full bg-slate-800/90 overflow-hidden">
                    <div
                      className="h-full rounded-full"
                      style={{
                        width: `${t.progress}%`,
                        background: 'linear-gradient(90deg, #22d3ee, #8b5cf6)',
                      }}
                    />
                  </div>
                )}
              </div>

              {t.status !== 'done' && (
                <div className="flex items-center gap-2 shrink-0">
                  <button
                    type="button"
                    onClick={() => void postponeTask(t.id, 24)}
                    className="px-2.5 py-1.5 rounded-lg text-xs text-slate-300 hover:text-white bg-slate-800/70 border border-slate-600/30 inline-flex items-center gap-1 cursor-pointer"
                  >
                    <Clock size={12} /> +1d
                  </button>
                  <button
                    type="button"
                    onClick={() => void completeTask(t.id)}
                    className="px-3 py-1.5 rounded-lg text-xs font-medium text-emerald-200 bg-emerald-500/15 border border-emerald-400/35 inline-flex items-center gap-1 cursor-pointer"
                  >
                    <Check size={12} /> Done
                  </button>
                </div>
              )}
            </div>
          ))}
        </AuraCard>
      )}

      {/* Board View */}
      {layout === 'board' && (
        <div className="grid md:grid-cols-2 xl:grid-cols-4 gap-3.5 items-start">
          {columns.map((col) => {
            const colItems = tasks.filter((t) => t.status === col.key);
            return (
              <AuraCard key={col.key} className="p-3.5 space-y-3">
                <div className="flex items-center justify-between px-1">
                  <span className="text-xs font-medium text-slate-200">{col.label}</span>
                  <span className="font-mono text-[11px] text-slate-400">{colItems.length}</span>
                </div>
                <div className="space-y-2.5">
                  {colItems.length === 0 ? (
                    <div className="text-[11px] text-slate-500 px-1 py-4 text-center">Empty</div>
                  ) : (
                    colItems.map((t) => (
                      <div
                        key={t.id}
                        className="rounded-xl p-3 bg-slate-950/60 border border-slate-400/10 space-y-2"
                      >
                        <div className="text-xs font-medium text-slate-100 leading-snug">{t.title}</div>
                        <div className="flex flex-wrap items-center justify-between gap-1.5">
                          <PriorityBadge priority={t.priority} />
                          {t.status !== 'done' && (
                            <button
                              type="button"
                              onClick={() => void completeTask(t.id)}
                              className="text-[10.5px] text-emerald-300 hover:text-emerald-200 cursor-pointer"
                            >
                              Done
                            </button>
                          )}
                        </div>
                        {t.project && (
                          <div className="text-[10.5px] text-sky-300/80">{t.project}</div>
                        )}
                      </div>
                    ))
                  )}
                </div>
              </AuraCard>
            );
          })}
        </div>
      )}
    </div>
  );
}
