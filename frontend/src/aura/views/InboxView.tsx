import { useState } from 'react';
import { Calendar, Check, Inbox, Mail, Send, ShieldCheck } from 'lucide-react';
import { useAura } from '../auraStore';
import { AuraCard, EmptyState, StatusPill } from '../components/UiPrimitives';

export function InboxView() {
  const { emails, sendEmailWithApproval, demoMode } = useAura();
  const [selectedId, setSelectedId] = useState<string>(emails[0]?.id ?? '');
  const [draftEdits, setDraftEdits] = useState<Record<string, string>>({});

  if (!demoMode && emails.length === 0) {
    return (
      <EmptyState
        icon={<Inbox size={20} />}
        title="Gmail not connected yet"
        description="AURA only reads approved senders after OAuth setup and never sends outgoing email without explicit approval. Toggle Demo Data in the header to preview Inbox summaries and draft approvals."
      />
    );
  }

  const active = emails.find((e) => e.id === selectedId) ?? emails[0];
  const currentDraft = active ? (draftEdits[active.id] ?? active.suggestedDraft) : '';

  return (
    <div className="grid lg:grid-cols-[340px_1fr] gap-4 items-start">
      {/* Message List */}
      <AuraCard className="divide-y divide-slate-400/10 overflow-hidden">
        {emails.map((em) => {
          const isSelected = active?.id === em.id;
          return (
            <button
              key={em.id}
              type="button"
              onClick={() => setSelectedId(em.id)}
              className="w-full text-left p-4 space-y-1.5 transition-colors cursor-pointer"
              style={{
                background: isSelected ? 'rgba(56, 189, 248, 0.1)' : 'transparent',
                borderLeft: isSelected ? '2px solid #38bdf8' : '2px solid transparent',
              }}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-medium text-slate-100 truncate">{em.sender}</span>
                <span className="text-[10.5px] font-mono text-slate-400 shrink-0">{em.receivedAt}</span>
              </div>
              <div className="text-[12.5px] text-slate-200 truncate">{em.subject}</div>
              <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                {em.importance === 'high' && <StatusPill label="Important" tone="amber" />}
                {em.detectedDeadline && <StatusPill label={em.detectedDeadline} tone="rose" />}
                {em.sent && <StatusPill label="Sent (Approved)" tone="emerald" />}
              </div>
            </button>
          );
        })}
      </AuraCard>

      {/* Summary + Commitments + Approval-gated Draft Review */}
      {active && (
        <AuraCard className="p-5 space-y-5">
          <div className="space-y-2 pb-4 border-b border-slate-400/10">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <h2 className="text-base font-medium text-slate-100">{active.subject}</h2>
                <p className="text-xs text-slate-400 mt-0.5 inline-flex items-center gap-1.5">
                  <Mail size={12} /> {active.sender} ({active.senderEmail}) · {active.receivedAt}
                </p>
              </div>
              {active.detectedDeadline && (
                <span className="inline-flex items-center gap-1.5 text-xs text-rose-300 font-mono">
                  <Calendar size={13} /> {active.detectedDeadline}
                </span>
              )}
            </div>
            <p className="text-xs text-slate-200 leading-relaxed bg-slate-950/50 rounded-xl p-3 border border-slate-400/10">
              <span className="text-sky-300 font-medium">Summary: </span>
              {active.summary}
            </p>
          </div>

          {active.extractedCommitments.length > 0 && (
            <div className="space-y-2">
              <div className="text-[11px] font-medium uppercase tracking-wider text-slate-300">
                Extracted Commitments
              </div>
              <ul className="space-y-1.5">
                {active.extractedCommitments.map((c, idx) => (
                  <li key={idx} className="text-xs text-slate-200 flex items-center gap-2">
                    <span className="w-1.5 h-1.5 rounded-full bg-violet-400 shrink-0" />
                    {c}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* Outgoing Email Draft & Explicit Approval */}
          <div className="space-y-2.5 pt-2 border-t border-slate-400/10">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-medium text-slate-200">
                Draft Response (Approval Required to Send)
              </span>
              <span className="inline-flex items-center gap-1 text-[10.5px] text-emerald-300">
                <ShieldCheck size={12} /> Never auto-sends
              </span>
            </div>
            {active.followUpHint && (
              <p className="text-[11px] text-violet-300">Tip: {active.followUpHint}</p>
            )}
            <textarea
              id={`aura-draft-${active.id}`}
              name="email-draft"
              rows={7}
              value={currentDraft}
              onChange={(e) => setDraftEdits((prev) => ({ ...prev, [active.id]: e.target.value }))}
              className="w-full rounded-xl bg-slate-950/60 border border-slate-400/15 p-3 text-xs text-slate-100 leading-relaxed outline-none focus:border-sky-400/40"
            />
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[11px] text-slate-400">
                Clicking Send opens the explicit Tier-3 review modal.
              </span>
              <button
                type="button"
                disabled={active.sent}
                onClick={() => sendEmailWithApproval(active.id, currentDraft)}
                className="px-4 py-2 rounded-xl text-xs font-medium text-white inline-flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
                style={{
                  background: active.sent
                    ? 'rgba(52, 211, 153, 0.25)'
                    : 'linear-gradient(135deg, #0ea5e9, #7c3aed)',
                }}
              >
                {active.sent ? (
                  <>
                    <Check size={13} /> Approved &amp; Sent
                  </>
                ) : (
                  <>
                    <Send size={13} /> Review &amp; Approve Send
                  </>
                )}
              </button>
            </div>
          </div>
        </AuraCard>
      )}
    </div>
  );
}
