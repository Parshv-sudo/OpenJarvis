import { AlertTriangle, Check, ShieldAlert, X } from 'lucide-react';
import type { ApprovalRequest, AuraConflict, PriorityLevel } from '../types';

export function AuraCard({
  children,
  className = '',
  elevated = false,
}: {
  children: React.ReactNode;
  className?: string;
  elevated?: boolean;
}) {
  return (
    <div
      className={`${elevated ? 'aura-surface-elevated' : 'aura-surface'} rounded-2xl ${className}`}
    >
      {children}
    </div>
  );
}

export function SectionHeader({
  title,
  subtitle,
  action,
}: {
  title: string;
  subtitle?: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex items-start justify-between gap-3">
      <div>
        <h2 className="text-[15px] font-medium tracking-tight text-slate-100">{title}</h2>
        {subtitle && <p className="text-xs text-slate-400 mt-0.5">{subtitle}</p>}
      </div>
      {action}
    </div>
  );
}

const PRIORITY_STYLE: Record<PriorityLevel, { bg: string; text: string; dot: string; label: string }> = {
  urgent: { bg: 'rgba(244, 63, 94, 0.14)', text: '#fda4af', dot: '#fb7185', label: 'Urgent' },
  high: { bg: 'rgba(245, 158, 11, 0.14)', text: '#fcd34d', dot: '#f59e0b', label: 'High' },
  normal: { bg: 'rgba(56, 189, 248, 0.12)', text: '#7dd3fc', dot: '#38bdf8', label: 'Normal' },
  low: { bg: 'rgba(148, 163, 184, 0.12)', text: '#cbd5e1', dot: '#94a3b8', label: 'Low' },
};

export function PriorityBadge({ priority }: { priority: PriorityLevel }) {
  const s = PRIORITY_STYLE[priority] ?? PRIORITY_STYLE.normal;
  return (
    <span
      className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[11px] font-medium whitespace-nowrap"
      style={{ background: s.bg, color: s.text }}
    >
      <span className="w-1.5 h-1.5 rounded-full" style={{ background: s.dot }} />
      {s.label}
    </span>
  );
}

export function StatusPill({
  label,
  tone = 'cyan',
  dot = false,
}: {
  label: string;
  tone?: 'cyan' | 'violet' | 'emerald' | 'amber' | 'rose' | 'slate';
  dot?: boolean;
}) {
  const map = {
    cyan: { bg: 'rgba(56, 189, 248, 0.12)', bd: 'rgba(56, 189, 248, 0.28)', tx: '#7dd3fc', dt: '#38bdf8' },
    violet: { bg: 'rgba(139, 92, 246, 0.14)', bd: 'rgba(139, 92, 246, 0.32)', tx: '#c4b5fd', dt: '#a78bfa' },
    emerald: { bg: 'rgba(52, 211, 153, 0.12)', bd: 'rgba(52, 211, 153, 0.28)', tx: '#6ee7b7', dt: '#34d399' },
    amber: { bg: 'rgba(245, 158, 11, 0.14)', bd: 'rgba(245, 158, 11, 0.32)', tx: '#fcd34d', dt: '#f59e0b' },
    rose: { bg: 'rgba(244, 63, 94, 0.14)', bd: 'rgba(244, 63, 94, 0.32)', tx: '#fda4af', dt: '#fb7185' },
    slate: { bg: 'rgba(148, 163, 184, 0.1)', bd: 'rgba(148, 163, 184, 0.2)', tx: '#cbd5e1', dt: '#94a3b8' },
  }[tone];

  return (
    <span
      className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[10px] font-medium tracking-wide uppercase whitespace-nowrap"
      style={{ background: map.bg, border: `1px solid ${map.bd}`, color: map.tx }}
    >
      {dot && <span className="w-1.5 h-1.5 rounded-full" style={{ background: map.dt }} />}
      {label}
    </span>
  );
}

export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="aura-surface rounded-2xl p-8 text-center flex flex-col items-center gap-3">
      <div
        className="w-11 h-11 rounded-2xl flex items-center justify-center text-sky-300"
        style={{
          background: 'rgba(56, 189, 248, 0.08)',
          border: '1px solid rgba(56, 189, 248, 0.2)',
        }}
      >
        {icon}
      </div>
      <div className="space-y-1 max-w-sm">
        <p className="text-sm font-medium text-slate-100">{title}</p>
        <p className="text-xs text-slate-400 leading-relaxed">{description}</p>
      </div>
      {action}
    </div>
  );
}

export function ConflictCard({
  conflict,
  onChoose,
}: {
  conflict: AuraConflict;
  onChoose: (conflictId: string, optionId: string) => void;
}) {
  return (
    <div
      className="rounded-2xl p-4 sm:p-5 space-y-4"
      style={{
        background: conflict.resolvedOption
          ? 'rgba(16, 40, 36, 0.45)'
          : 'rgba(38, 26, 12, 0.42)',
        border: `1px solid ${
          conflict.resolvedOption
            ? 'rgba(52, 211, 153, 0.3)'
            : 'rgba(245, 158, 11, 0.34)'
        }`,
      }}
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="space-y-1">
          <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-amber-300">
            <AlertTriangle size={14} />
            {conflict.resolvedOption ? 'Conflict Resolution Approved' : 'Schedule Conflict · Approval Required'}
          </div>
          <h3 className="text-base font-medium text-slate-100">{conflict.title}</h3>
          <p className="text-xs text-slate-300 leading-relaxed">{conflict.explanation}</p>
        </div>
        <StatusPill
          label={conflict.resolvedOption ? 'Confirmed' : 'Pending'}
          tone={conflict.resolvedOption ? 'emerald' : 'amber'}
          dot
        />
      </div>

      <div className="grid sm:grid-cols-2 gap-2.5 text-xs">
        <div className="rounded-xl px-3 py-2.5 bg-slate-950/50 border border-slate-400/10">
          <div className="text-slate-400 text-[10px] uppercase tracking-wider">Event A</div>
          <div className="text-slate-100 font-medium mt-0.5">{conflict.eventA.title}</div>
          <div className="text-sky-300 font-mono text-[11px] mt-0.5">{conflict.eventA.time}</div>
        </div>
        <div className="rounded-xl px-3 py-2.5 bg-slate-950/50 border border-slate-400/10">
          <div className="text-slate-400 text-[10px] uppercase tracking-wider">Event B</div>
          <div className="text-slate-100 font-medium mt-0.5">{conflict.eventB.title}</div>
          <div className="text-violet-300 font-mono text-[11px] mt-0.5">{conflict.eventB.time}</div>
        </div>
      </div>

      <div className="text-xs text-slate-300">
        <span className="text-sky-300 font-medium">Suggested: </span>
        {conflict.suggestedResolution}
      </div>

      {conflict.resolvedOption ? (
        <div className="inline-flex items-center gap-1.5 text-xs text-emerald-300 font-medium">
          <Check size={14} /> Approved action: {conflict.resolvedOption}
        </div>
      ) : (
        <div className="flex flex-wrap gap-2">
          {conflict.options.map((opt, idx) => (
            <button
              key={opt.id}
              type="button"
              onClick={() => onChoose(conflict.id, opt.id)}
              className="px-3 py-2 rounded-xl text-xs font-medium cursor-pointer transition-colors"
              style={{
                background:
                  idx === 0
                    ? 'linear-gradient(135deg, rgba(56,189,248,0.22), rgba(139,92,246,0.22))'
                    : 'rgba(15, 23, 42, 0.72)',
                border:
                  idx === 0
                    ? '1px solid rgba(56, 189, 248, 0.45)'
                    : '1px solid rgba(148, 163, 184, 0.2)',
                color: idx === 0 ? '#f0f9ff' : '#cbd5e1',
              }}
              title={opt.detail}
            >
              {opt.id === 'move_b' ? `Approve: ${opt.label}` : opt.id === 'shorten_b' ? `Modify: ${opt.label}` : opt.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export function ApprovalModal({
  approval,
  onResolve,
}: {
  approval: ApprovalRequest | null;
  onResolve: (approved: boolean) => void;
}) {
  if (!approval) return null;
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      style={{ background: 'rgba(4, 6, 12, 0.76)', backdropFilter: 'blur(8px)' }}
      role="dialog"
      aria-modal="true"
      aria-labelledby="aura-approval-title"
    >
      <div className="aura-surface-elevated w-full max-w-md rounded-2xl p-6 space-y-4 shadow-2xl">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div
              className="w-9 h-9 rounded-xl flex items-center justify-center shrink-0"
              style={{
                background:
                  approval.riskLevel === 'high'
                    ? 'rgba(245, 158, 11, 0.16)'
                    : 'rgba(56, 189, 248, 0.14)',
                color: approval.riskLevel === 'high' ? '#fbbf24' : '#38bdf8',
                border: `1px solid ${
                  approval.riskLevel === 'high'
                    ? 'rgba(245, 158, 11, 0.35)'
                    : 'rgba(56, 189, 248, 0.3)'
                }`,
              }}
            >
              <ShieldAlert size={18} />
            </div>
            <div>
              <p className="text-[10px] font-mono uppercase tracking-widest text-slate-400">
                Explicit Approval Required
              </p>
              <h3 id="aura-approval-title" className="text-base font-medium text-slate-100">
                {approval.title}
              </h3>
            </div>
          </div>
          <button
            type="button"
            onClick={() => onResolve(false)}
            className="text-slate-400 hover:text-slate-100 cursor-pointer p-1"
            aria-label="Cancel approval"
          >
            <X size={16} />
          </button>
        </div>

        <p className="text-xs text-slate-300 leading-relaxed">{approval.summary}</p>

        <div className="rounded-xl p-3 bg-slate-950/60 border border-slate-400/10 space-y-1.5">
          <div className="text-[10px] font-mono uppercase tracking-wider text-slate-400">
            Exact Changes / Scope
          </div>
          <ul className="space-y-1 text-xs text-slate-200">
            {approval.changes.map((c, idx) => (
              <li key={idx} className="flex items-start gap-2">
                <span className="w-1.5 h-1.5 rounded-full bg-sky-400 mt-1.5 shrink-0" />
                <span>{c}</span>
              </li>
            ))}
          </ul>
        </div>

        {approval.requireStepUpNote && (
          <p className="text-[11px] text-amber-300/90 leading-relaxed">
            {approval.requireStepUpNote}
          </p>
        )}

        <div className="flex items-center justify-end gap-2 pt-1">
          <button
            type="button"
            onClick={() => onResolve(false)}
            className="px-4 py-2 rounded-xl text-xs font-medium text-slate-300 hover:text-white bg-slate-800/70 border border-slate-600/30 cursor-pointer"
          >
            Deny / Cancel
          </button>
          <button
            type="button"
            onClick={() => onResolve(true)}
            className="px-4 py-2 rounded-xl text-xs font-medium text-white cursor-pointer"
            style={{
              background: 'linear-gradient(135deg, #0ea5e9, #7c3aed)',
              boxShadow: '0 0 20px rgba(56, 189, 248, 0.25)',
            }}
          >
            Approve &amp; Confirm
          </button>
        </div>
      </div>
    </div>
  );
}
