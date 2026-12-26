import { FormEvent, useState } from 'react';
import { Brain, Check, Edit3, Plus, ShieldCheck, Trash2 } from 'lucide-react';
import { useAura } from '../auraStore';
import { AuraCard, EmptyState, StatusPill } from '../components/UiPrimitives';
import type { AuraMemory } from '../types';

export function MemoryView() {
  const { memories, approveMemory, updateMemoryValue, deleteMemory, addMemory, demoMode } = useAura();
  const [cat, setCat] = useState<'all' | AuraMemory['category']>('all');
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editDraft, setEditDraft] = useState('');
  const [newLabel, setNewLabel] = useState('');
  const [newValue, setNewValue] = useState('');
  const [newCat, setNewCat] = useState<AuraMemory['category']>('preference');

  if (!demoMode && memories.length === 0) {
    return (
      <EmptyState
        icon={<Brain size={20} />}
        title="Selective Memory is empty"
        description="AURA never silently stores chats or preferences — every long-term memory entry requires explicit Tier-3 approval. Toggle Demo Data in the header to preview the Memory manager."
      />
    );
  }

  const visible = memories.filter((m) => (cat === 'all' ? true : m.category === cat));

  const handleAdd = (e: FormEvent) => {
    e.preventDefault();
    if (!newLabel.trim() || !newValue.trim()) return;
    addMemory(newLabel.trim(), newValue.trim(), newCat);
    setNewLabel('');
    setNewValue('');
  };

  return (
    <div className="space-y-5">
      {/* Add Memory Form (requires approval modal) */}
      <form onSubmit={handleAdd} className="aura-surface rounded-2xl p-4 grid md:grid-cols-[180px_1fr_140px_auto] gap-2.5">
        <input
          id="aura-mem-label"
          name="memory-label"
          value={newLabel}
          onChange={(e) => setNewLabel(e.target.value)}
          placeholder="Memory title..."
          className="rounded-xl bg-slate-950/60 border border-slate-400/15 px-3 py-2 text-xs text-slate-100 outline-none"
        />
        <input
          id="aura-mem-value"
          name="memory-value"
          value={newValue}
          onChange={(e) => setNewValue(e.target.value)}
          placeholder="Preference, fact, or workflow to remember..."
          className="rounded-xl bg-slate-950/60 border border-slate-400/15 px-3 py-2 text-xs text-slate-100 outline-none"
        />
        <select
          id="aura-mem-cat"
          name="memory-category"
          value={newCat}
          onChange={(e) => setNewCat(e.target.value as AuraMemory['category'])}
          className="rounded-xl bg-slate-950/60 border border-slate-400/15 px-2.5 py-2 text-xs text-slate-200"
        >
          <option value="preference">Preference</option>
          <option value="pattern">Pattern</option>
          <option value="workflow">Workflow</option>
          <option value="fact">Fact</option>
        </select>
        <button
          type="submit"
          className="px-3.5 py-2 rounded-xl text-xs font-medium text-white inline-flex items-center justify-center gap-1 cursor-pointer"
          style={{ background: 'linear-gradient(135deg, #0ea5e9, #7c3aed)' }}
        >
          <Plus size={13} /> Save
        </button>
      </form>

      {/* Category Filter */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1.5">
          {(['all', 'preference', 'pattern', 'workflow', 'fact'] as const).map((c) => (
            <button
              key={c}
              type="button"
              onClick={() => setCat(c)}
              className="px-3 py-1.5 rounded-full text-xs capitalize cursor-pointer"
              style={{
                background: cat === c ? 'rgba(139, 92, 246, 0.2)' : 'rgba(13, 19, 34, 0.72)',
                border: `1px solid ${cat === c ? 'rgba(139, 92, 246, 0.45)' : 'rgba(148, 163, 184, 0.16)'}`,
                color: cat === c ? '#ede9fe' : '#94a3b8',
              }}
            >
              {c}
            </button>
          ))}
        </div>
        <span className="inline-flex items-center gap-1.5 text-[11px] text-emerald-300">
          <ShieldCheck size={13} /> Approval-gated selective memory
        </span>
      </div>

      {/* Memory Cards */}
      <div className="grid md:grid-cols-2 gap-4">
        {visible.map((m) => {
          const editing = editingId === m.id;
          return (
            <AuraCard key={m.id} className="p-4 flex flex-col justify-between gap-3">
              <div className="space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <StatusPill label={m.category} tone="violet" />
                    <StatusPill
                      label={m.approved ? 'Approved' : 'Pending Approval'}
                      tone={m.approved ? 'emerald' : 'amber'}
                      dot
                    />
                  </div>
                  <span className="font-mono text-[10.5px] text-slate-500">{m.createdAt}</span>
                </div>
                <h3 className="text-sm font-medium text-slate-100">{m.label}</h3>

                {editing ? (
                  <div className="space-y-2">
                    <textarea
                      id={`aura-mem-edit-${m.id}`}
                      name="memory-edit"
                      rows={3}
                      value={editDraft}
                      onChange={(e) => setEditDraft(e.target.value)}
                      className="w-full rounded-xl bg-slate-950/70 border border-sky-400/40 p-2.5 text-xs text-slate-100 outline-none"
                    />
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={() => {
                          updateMemoryValue(m.id, editDraft);
                          setEditingId(null);
                        }}
                        className="px-3 py-1 rounded-lg text-xs font-medium text-emerald-200 bg-emerald-500/15 border border-emerald-400/35 cursor-pointer"
                      >
                        Save edit
                      </button>
                      <button
                        type="button"
                        onClick={() => setEditingId(null)}
                        className="px-2.5 py-1 rounded-lg text-xs text-slate-400 cursor-pointer"
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                ) : (
                  <p className="text-xs text-slate-300 leading-relaxed">{m.value}</p>
                )}

                <div className="text-[10.5px] text-slate-500 font-mono">
                  {m.source} · History: {m.history[m.history.length - 1]}
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-400/10">
                <button
                  type="button"
                  onClick={() => approveMemory(m.id, !m.approved)}
                  className="inline-flex items-center gap-1 text-xs font-medium cursor-pointer"
                  style={{ color: m.approved ? '#94a3b8' : '#34d399' }}
                >
                  <Check size={13} />
                  {m.approved ? 'Pause memory' : 'Approve & keep'}
                </button>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setEditingId(m.id);
                      setEditDraft(m.value);
                    }}
                    className="p-1.5 rounded-lg text-slate-400 hover:text-sky-300 bg-slate-900/60 cursor-pointer"
                    aria-label={`Edit ${m.label}`}
                  >
                    <Edit3 size={13} />
                  </button>
                  <button
                    type="button"
                    onClick={() => deleteMemory(m.id)}
                    className="p-1.5 rounded-lg text-slate-400 hover:text-rose-300 bg-slate-900/60 cursor-pointer"
                    aria-label={`Delete ${m.label}`}
                  >
                    <Trash2 size={13} />
                  </button>
                </div>
              </div>
            </AuraCard>
          );
        })}
      </div>
    </div>
  );
}
