import { useMemo, useState } from 'react';
import { Calendar, Clock, MapPin, ShieldCheck } from 'lucide-react';
import { useAura } from '../auraStore';
import { AuraCard, ConflictCard, EmptyState, PriorityBadge, SectionHeader, StatusPill } from '../components/UiPrimitives';

type CalMode = 'day' | 'week' | 'month';

export function AgendaView() {
  const { events, conflicts, resolveConflict, demoMode } = useAura();
  const [mode, setMode] = useState<CalMode>('day');

  const today = new Date().toISOString().slice(0, 10);
  const dayEvents = useMemo(() => events.filter((e) => e.date === today), [events, today]);

  const monthDays = useMemo(() => {
    const now = new Date();
    const y = now.getFullYear();
    const m = now.getMonth();
    const total = new Date(y, m + 1, 0).getDate();
    return Array.from({ length: total }, (_, idx) => {
      const dayNum = idx + 1;
      const iso = `${y}-${String(m + 1).padStart(2, '0')}-${String(dayNum).padStart(2, '0')}`;
      return { dayNum, iso, count: events.filter((e) => e.date === iso).length };
    });
  }, [events]);

  if (!demoMode && events.length === 0) {
    return (
      <EmptyState
        icon={<Calendar size={20} />}
        title="Google Calendar not connected yet"
        description="Connect client_secret.json via `jarvis google auth` to sync meetings offline to Android while preserving birthdays and anniversaries. Toggle Demo Data in the header to preview the full Agenda & conflict resolver."
      />
    );
  }

  return (
    <div className="space-y-6">
      {/* Top Controls */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex p-1 rounded-xl aura-surface">
          {(['day', 'week', 'month'] as CalMode[]).map((m) => (
            <button
              key={m}
              type="button"
              onClick={() => setMode(m)}
              className="px-3.5 py-1.5 rounded-lg text-xs font-medium capitalize cursor-pointer transition-colors"
              style={{
                background: mode === m ? 'rgba(56, 189, 248, 0.18)' : 'transparent',
                color: mode === m ? '#e0f2fe' : '#94a3b8',
              }}
            >
              {m}
            </button>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <StatusPill label="Google Calendar: Preview" tone="violet" dot />
          <StatusPill label="Birthdays Protected" tone="emerald" />
        </div>
      </div>

      {/* Explicit Conflict Resolution Panel */}
      {conflicts.map((cf) => (
        <ConflictCard key={cf.id} conflict={cf} onChoose={resolveConflict} />
      ))}

      {/* Day View Timeline */}
      {mode === 'day' && (
        <AuraCard className="p-5 space-y-4">
          <SectionHeader
            title="Today's Timeline"
            subtitle="Consequential events are never rescheduled automatically"
          />
          <div className="space-y-2.5">
            {dayEvents.map((ev) => (
              <div
                key={ev.id}
                className="rounded-xl p-4 flex flex-wrap items-center justify-between gap-3"
                style={{
                  background:
                    ev.status === 'current'
                      ? 'linear-gradient(90deg, rgba(56,189,248,0.12), rgba(139,92,246,0.08))'
                      : 'rgba(15, 23, 42, 0.55)',
                  border: `1px solid ${
                    ev.status === 'current' ? 'rgba(56,189,248,0.4)' : 'rgba(148,163,184,0.12)'
                  }`,
                }}
              >
                <div className="flex items-start gap-4 min-w-0">
                  <div className="w-24 shrink-0 font-mono text-xs text-sky-300 pt-0.5">
                    {ev.start} – {ev.end}
                  </div>
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-medium text-slate-100">{ev.title}</span>
                      {ev.status === 'current' && <StatusPill label="In Progress" tone="cyan" dot />}
                      {ev.protected && (
                        <span className="inline-flex items-center gap-1 text-[10px] text-emerald-300">
                          <ShieldCheck size={12} /> Protected
                        </span>
                      )}
                    </div>
                    <div className="flex flex-wrap items-center gap-3 text-[11.5px] text-slate-400">
                      <span className="inline-flex items-center gap-1">
                        <Clock size={12} /> {ev.durationMin} min
                      </span>
                      {ev.location && (
                        <span className="inline-flex items-center gap-1">
                          <MapPin size={12} /> {ev.location}
                        </span>
                      )}
                    </div>
                  </div>
                </div>
                <PriorityBadge priority={ev.priority} />
              </div>
            ))}
          </div>
        </AuraCard>
      )}

      {/* Week View */}
      {mode === 'week' && (
        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-3">
          {events.map((ev) => (
            <AuraCard key={ev.id} className="p-4 space-y-2">
              <div className="flex items-center justify-between">
                <span className="font-mono text-[11px] text-sky-300">{ev.date}</span>
                <PriorityBadge priority={ev.priority} />
              </div>
              <div className="text-sm font-medium text-slate-100">{ev.title}</div>
              <div className="text-xs text-slate-400">
                {ev.all_day ? 'All day · Protected' : `${ev.start} – ${ev.end} (${ev.durationMin}m)`}
              </div>
            </AuraCard>
          ))}
        </div>
      )}

      {/* Month View */}
      {mode === 'month' && (
        <AuraCard className="p-5 space-y-3">
          <SectionHeader title="Month Overview" subtitle="Highlighted dates contain scheduled events" />
          <div className="grid grid-cols-7 gap-2">
            {monthDays.map((d) => {
              const isToday = d.iso === today;
              return (
                <div
                  key={d.iso}
                  className="rounded-xl p-2.5 min-h-[68px] flex flex-col justify-between"
                  style={{
                    background: isToday
                      ? 'rgba(56, 189, 248, 0.16)'
                      : 'rgba(15, 23, 42, 0.45)',
                    border: `1px solid ${
                      isToday ? 'rgba(56, 189, 248, 0.5)' : 'rgba(148, 163, 184, 0.1)'
                    }`,
                  }}
                >
                  <span className="text-xs font-mono text-slate-200">{d.dayNum}</span>
                  {d.count > 0 && (
                    <span className="text-[10px] font-mono text-violet-300">
                      {d.count} event{d.count > 1 ? 's' : ''}
                    </span>
                  )}
                </div>
              );
            })}
          </div>
        </AuraCard>
      )}
    </div>
  );
}
