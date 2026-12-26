import { useState } from 'react';
import { Activity, AlertTriangle, CheckCircle2, ShieldCheck } from 'lucide-react';
import { useAura } from '../auraStore';
import { AuraCard, EmptyState, SectionHeader, StatusPill } from '../components/UiPrimitives';

export function AuditLogView() {
  const { auditEntries, auditSummary } = useAura();
  const [filter, setFilter] = useState<'all' | 'ok' | 'failed' | 'blocked'>('all');

  const visible = auditEntries.filter((e) => (filter === 'all' ? true : e.status === filter));

  return (
    <div className="space-y-5">
      {/* Live SHA-256 Chain Verification Summary */}
      <AuraCard className="p-5 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div
            className="w-10 h-10 rounded-xl flex items-center justify-center"
            style={{
              background:
                auditSummary?.chain_verified === false
                  ? 'rgba(244, 63, 94, 0.14)'
                  : 'rgba(52, 211, 153, 0.14)',
              color: auditSummary?.chain_verified === false ? '#fb7185' : '#34d399',
              border: `1px solid ${
                auditSummary?.chain_verified === false
                  ? 'rgba(244, 63, 94, 0.35)'
                  : 'rgba(52, 211, 153, 0.35)'
              }`,
            }}
          >
            <ShieldCheck size={20} />
          </div>
          <div>
            <div className="text-sm font-medium text-slate-100">
              SHA-256 Hash Chain:{' '}
              <span
                className={
                  auditSummary?.chain_verified === false ? 'text-rose-300' : 'text-emerald-300'
                }
              >
                {auditSummary ? (auditSummary.chain_verified ? 'VERIFIED' : 'TAMPERED') : 'Local Ready'}
              </span>
            </div>
            <div className="text-xs text-slate-400 font-mono mt-0.5">
              Live DB Events: {auditSummary?.total_events ?? 0} · Failures: {auditSummary?.failure_count ?? 0} · Metadata-only (zero secrets/prompts)
            </div>
          </div>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {(['all', 'ok', 'failed', 'blocked'] as const).map((f) => (
            <button
              key={f}
              type="button"
              onClick={() => setFilter(f)}
              className="px-3 py-1 rounded-full text-xs capitalize cursor-pointer"
              style={{
                background: filter === f ? 'rgba(56, 189, 248, 0.16)' : 'rgba(15, 23, 42, 0.72)',
                border: `1px solid ${filter === f ? 'rgba(56, 189, 248, 0.42)' : 'rgba(148, 163, 184, 0.16)'}`,
                color: filter === f ? '#e0f2fe' : '#94a3b8',
              }}
            >
              {f}
            </button>
          ))}
        </div>
      </AuraCard>

      {visible.length === 0 ? (
        <EmptyState
          icon={<Activity size={20} />}
          title="No matching audit records"
          description="Operational events, blocks, and approval decisions appear chronologically here without recording passwords or email bodies."
        />
      ) : (
        <AuraCard className="divide-y divide-slate-400/10 overflow-hidden">
          <div className="px-5 py-3">
            <SectionHeader title="Chronological Operations" subtitle="Failed and blocked actions are highlighted clearly" />
          </div>
          {visible.map((entry) => (
            <div
              key={entry.id}
              className="px-5 py-4 space-y-2"
              style={
                entry.status === 'failed'
                  ? { background: 'rgba(69, 10, 26, 0.3)', borderLeft: '2px solid #fb7185' }
                  : entry.status === 'blocked'
                    ? { background: 'rgba(69, 42, 10, 0.22)', borderLeft: '2px solid #f59e0b' }
                    : undefined
              }
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 min-w-0">
                  {entry.status === 'failed' ? (
                    <AlertTriangle size={14} className="text-rose-400 shrink-0" />
                  ) : entry.status === 'ok' ? (
                    <CheckCircle2 size={14} className="text-emerald-400 shrink-0" />
                  ) : (
                    <AlertTriangle size={14} className="text-amber-400 shrink-0" />
                  )}
                  <span className="font-mono text-xs font-medium text-slate-100 truncate">
                    {entry.action}
                  </span>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <StatusPill
                    label={`Exec: ${entry.status}`}
                    tone={entry.status === 'ok' ? 'emerald' : entry.status === 'failed' ? 'rose' : 'amber'}
                  />
                  <StatusPill
                    label={`Approval: ${entry.approvalStatus.replace('_', ' ')}`}
                    tone={
                      entry.approvalStatus === 'approved'
                        ? 'emerald'
                        : entry.approvalStatus === 'pending'
                          ? 'amber'
                          : entry.approvalStatus === 'denied'
                            ? 'rose'
                            : 'slate'
                    }
                  />
                  <span className="font-mono text-[11px] text-slate-400">{entry.timestamp}</span>
                </div>
              </div>

              <div className="text-xs text-slate-300 leading-relaxed">
                <span className="text-slate-400">Reason:</span> {entry.reason} ·{' '}
                <span className="text-slate-400">Source:</span> {entry.trigger}
              </div>

              {entry.dataAccessed.length > 0 && (
                <div className="flex flex-wrap items-center gap-1.5 text-[10.5px] font-mono text-sky-300/90">
                  <span className="text-slate-500">Data accessed:</span>
                  {entry.dataAccessed.map((d) => (
                    <span key={d} className="px-2 py-0.5 rounded bg-slate-900/70 border border-slate-400/10">
                      {d}
                    </span>
                  ))}
                </div>
              )}

              {entry.error && (
                <div className="rounded-lg px-3 py-2 bg-rose-950/50 border border-rose-500/30 text-xs text-rose-200 font-mono">
                  Error: {entry.error}
                </div>
              )}
            </div>
          ))}
        </AuraCard>
      )}
    </div>
  );
}
