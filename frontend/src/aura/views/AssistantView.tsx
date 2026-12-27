import { FormEvent, useState } from 'react';
import { Cpu, Send, ShieldCheck, Square, Terminal, Waves } from 'lucide-react';
import { useAura } from '../auraStore';
import { AuraCard, StatusPill } from '../components/UiPrimitives';
import { VoiceCore } from '../components/VoiceCore';

export function AssistantView() {
  const {
    voiceState,
    voiceFeedback,
    voiceFeedbackKind,
    continuousMode,
    setContinuousMode,
    wakePhrases,
    setWakePhrases,
    toggleVoice,
    toggleMute,
    interruptSpeaking,
    submitCommand,
    messages,
    status,
  } = useAura();
  const [draft, setDraft] = useState('');

  const handleSend = async (e: FormEvent) => {
    e.preventDefault();
    const text = draft.trim();
    if (!text) return;
    setDraft('');
    await submitCommand(text);
  };

  return (
    <div className="grid lg:grid-cols-[380px_1fr] gap-5 items-start">
      {/* Left: Prominent Voice Core */}
      <AuraCard elevated className="p-5 space-y-5 lg:sticky lg:top-0 overflow-hidden">
        <div className="flex items-center justify-between">
          <StatusPill label={status?.model ?? 'qwen3.5:4b'} tone="cyan" dot />
          <StatusPill label="0 MiB Voice VRAM" tone="emerald" />
        </div>

        <VoiceCore
          compact
          state={voiceState}
          feedback={voiceFeedback}
          feedbackKind={voiceFeedbackKind}
          onToggleVoice={() => void toggleVoice()}
          onToggleMute={toggleMute}
          onInterrupt={interruptSpeaking}
        />

        <div className="space-y-2.5 pt-2 border-t border-slate-400/10 text-xs">
          <label className="flex items-center justify-between gap-2 cursor-pointer">
            <span className="inline-flex items-center gap-2 text-slate-200">
              <Waves size={14} className="text-violet-300" />
              Always-available wake detection
            </span>
            <input
              type="checkbox"
              checked={continuousMode}
              onChange={(e) => setContinuousMode(e.target.checked)}
              className="accent-sky-400 w-4 h-4"
            />
          </label>
          <p className="text-[11px] text-slate-400 leading-relaxed">
            Local VAD and CPU transcription check for direct address; ordinary speech is discarded without reaching Ollama. Mute the microphone or turn this off to stop listening.
          </p>
          <label className="block space-y-1.5">
            <span className="text-[11px] font-medium text-slate-300">Wake phrases</span>
            <input
              aria-label="Configurable wake phrases"
              value={wakePhrases.join(', ')}
              onChange={(e) => setWakePhrases(e.target.value.split(','))}
              className="w-full rounded-lg bg-slate-950/60 border border-slate-400/15 px-2.5 py-2 text-[11px] text-slate-100 outline-none focus:border-sky-400/40"
            />
            <span className="block text-[10px] text-slate-500">
              Comma-separated · “Good Morning BayMax” starts the morning briefing.
            </span>
          </label>
          <p className="text-[10px] text-slate-500">
            Deterministic commands stay local; risky actions still require non-voice approval.
          </p>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {["what's due", 'check attendance for sem 4', 'send an email to professor'].map((cmd) => (
            <button
              key={cmd}
              type="button"
              onClick={() => void submitCommand(cmd)}
              className="px-2.5 py-1 rounded-lg text-[11px] font-mono text-slate-300 bg-slate-900/70 border border-slate-400/15 hover:border-sky-400/40 cursor-pointer"
            >
              “{cmd}”
            </button>
          ))}
        </div>
      </AuraCard>

      {/* Right: Conversation History + Tool Execution Badges */}
      <AuraCard className="flex flex-col min-h-[540px] max-h-[72vh]">
        <div className="px-5 py-3.5 border-b border-slate-400/10 flex items-center justify-between">
          <div className="flex items-center gap-2 text-sm font-medium text-slate-100">
            <Cpu size={15} className="text-sky-300" />
            Conversation &amp; Execution Log
          </div>
          {voiceState === 'speaking' && (
            <button
              type="button"
              onClick={interruptSpeaking}
              className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-[11px] font-medium text-violet-200 bg-violet-500/20 border border-violet-400/35 cursor-pointer"
            >
              <Square size={10} /> Interrupt reply
            </button>
          )}
        </div>

        <div className="aura-scroll flex-1 overflow-y-auto p-5 space-y-4">
          {messages.map((m) => (
            <div
              key={m.id}
              className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}
            >
              <div
                className="max-w-[85%] rounded-2xl px-4 py-3 space-y-2 text-[13px] leading-relaxed"
                style={
                  m.role === 'user'
                    ? {
                        background:
                          'linear-gradient(135deg, rgba(14,165,233,0.22), rgba(99,102,241,0.22))',
                        border: '1px solid rgba(56, 189, 248, 0.35)',
                        color: '#f1f5f9',
                      }
                    : {
                        background: 'rgba(15, 23, 42, 0.72)',
                        border: `1px solid ${
                          m.route === 'needs_confirm'
                            ? 'rgba(245, 158, 11, 0.38)'
                            : 'rgba(148, 163, 184, 0.14)'
                        }`,
                        color: '#e2e8f0',
                      }
                }
              >
                <p className="whitespace-pre-wrap">{m.content}</p>
                <div className="flex flex-wrap items-center gap-2 text-[10px] font-mono text-slate-400">
                  <span>{m.timestamp}</span>
                  {m.route && (
                    <StatusPill
                      label={m.route === 'needs_confirm' ? 'Approval gate' : m.route}
                      tone={
                        m.route === 'needs_confirm'
                          ? 'amber'
                          : m.route === 'deterministic'
                            ? 'emerald'
                            : 'violet'
                      }
                    />
                  )}
                  {m.toolsUsed?.map((tool) => (
                    <span
                      key={tool}
                      className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-slate-800/80 text-sky-300"
                    >
                      <Terminal size={10} />
                      {tool}
                    </span>
                  ))}
                  {m.interrupted && <span className="text-amber-300">(interrupted)</span>}
                </div>
              </div>
            </div>
          ))}
        </div>

        <form
          onSubmit={handleSend}
          className="p-3.5 border-t border-slate-400/10 flex items-center gap-2"
        >
          <input
            id="aura-assistant-input"
            name="assistant-message"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder="Text input fallback — ask or command BayMax..."
            className="flex-1 rounded-xl bg-slate-950/60 border border-slate-400/15 px-3.5 py-2.5 text-[13px] text-slate-100 placeholder:text-slate-500 outline-none focus:border-sky-400/40"
          />
          <button
            type="submit"
            className="px-4 py-2.5 rounded-xl text-xs font-medium text-white inline-flex items-center gap-1.5 cursor-pointer"
            style={{
              background: 'linear-gradient(135deg, #0ea5e9, #7c3aed)',
            }}
          >
            <Send size={13} /> Send
          </button>
        </form>
        <div className="px-5 pb-2.5 text-[10.5px] text-slate-500 inline-flex items-center gap-1.5">
          <ShieldCheck size={12} className="text-emerald-400" />
          Chats remain local-only · Voice audio never persisted to disk
        </div>
      </AuraCard>
    </div>
  );
}
