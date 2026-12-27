import { Mic, MicOff, Square } from 'lucide-react';
import type { VoiceState } from '../types';

const LEFT_BARS = [14, 22, 34, 26, 48, 62, 42, 74, 58, 88, 66, 96, 78, 60, 86, 54, 44, 68, 40, 28, 36, 20, 14];
const RIGHT_BARS = [14, 22, 36, 28, 46, 68, 44, 82, 56, 94, 72, 88, 62, 78, 52, 66, 42, 34, 48, 26, 20, 16, 12];

function barColorLeft(idx: number, total: number): string {
  const t = idx / Math.max(1, total - 1);
  if (t < 0.45) return '#22d3ee';
  if (t < 0.8) return '#38bdf8';
  return '#60a5fa';
}

function barColorRight(idx: number, total: number): string {
  const t = idx / Math.max(1, total - 1);
  if (t < 0.35) return '#818cf8';
  if (t < 0.72) return '#a855f7';
  return '#7c3aed';
}

export function VoiceCore({
  state,
  feedback,
  feedbackKind = 'idle',
  compact = false,
  onToggleVoice,
  onToggleMute,
  onInterrupt,
}: {
  state: VoiceState;
  feedback: string;
  feedbackKind?: 'idle' | 'ok' | 'warn' | 'llm';
  compact?: boolean;
  onToggleVoice: () => void;
  onToggleMute: () => void;
  onInterrupt?: () => void;
}) {
  const listening =
    state === 'listening' ||
    state === 'passive_listening' ||
    state === 'active_conversation' ||
    state === 'waiting_for_response';
  const animClass =
    state === 'muted'
      ? ''
      : listening || state === 'speaking'
        ? 'aura-wave-active'
        : state === 'processing'
          ? 'aura-wave-process'
          : 'aura-wave-idle';

  const orbSize = compact ? 'w-24 h-24 md:w-28 md:h-28' : 'w-32 h-32 md:w-40 md:h-40';
  const waveHeight = compact ? 64 : 96;

  const stateTitle =
    state === 'muted'
      ? 'Microphone muted'
      : state === 'passive_listening'
        ? 'Passive listening'
        : state === 'wake_detected'
          ? 'BayMax addressed'
          : state === 'active_conversation'
            ? 'Conversation active'
            : state === 'waiting_for_response'
              ? 'Ready for a follow-up'
              : state === 'cooldown'
                ? 'Returning to passive listening'
                : state === 'listening'
                  ? 'Listening...'
                  : state === 'processing'
                    ? 'Processing your request...'
                    : state === 'speaking'
                      ? 'Speaking...'
                      : 'Tap to speak';

  const feedbackColor =
    feedbackKind === 'warn'
      ? 'text-amber-300'
      : feedbackKind === 'ok'
        ? 'text-emerald-300'
        : feedbackKind === 'llm'
          ? 'text-sky-300'
          : 'text-slate-400';

  const leftBars = compact ? LEFT_BARS.slice(10) : LEFT_BARS;
  const rightBars = compact ? RIGHT_BARS.slice(0, 13) : RIGHT_BARS;

  return (
    <div className="flex flex-col items-center text-center select-none w-full overflow-hidden">
      {/* Signature Voxis-inspired Horizontal Waveform + Glowing Gradient Ring */}
      <div className={`relative w-full flex items-center justify-center overflow-hidden ${compact ? 'h-28 md:h-32 px-1' : 'h-40 md:h-48'}`}>
        {/* Soft horizontal ambient glow line */}
        {state !== 'muted' && (
          <div
            className="absolute inset-x-4 md:inset-x-8 h-[2px] rounded-full pointer-events-none opacity-60"
            style={{
              background:
                'linear-gradient(90deg, transparent 0%, #22d3ee 28%, #3b82f6 44%, #a855f7 60%, #7c3aed 76%, transparent 100%)',
              filter: 'blur(3px)',
            }}
          />
        )}

        {/* Left symmetric cyan/blue waveform */}
        <div
          className={`hidden sm:flex items-center justify-end gap-[3px] flex-1 min-w-0 overflow-hidden ${
            compact ? 'max-w-[96px] pr-2' : 'md:gap-[4px] max-w-[260px] pr-2 md:pr-4'
          }`}
          style={{ height: waveHeight }}
          aria-hidden="true"
        >
          {leftBars.map((pct, i) => {
            const h = state === 'muted' ? 6 : Math.max(8, Math.round((pct / 100) * waveHeight));
            return (
              <span
                key={`l-${i}`}
                className={`w-[2.5px] shrink-0 rounded-full origin-center ${animClass}`}
                style={{
                  height: `${h}px`,
                  background: state === 'muted' ? 'rgba(148,163,184,0.22)' : barColorLeft(i, leftBars.length),
                  animationDelay: `${(i * 75) % 900}ms`,
                  opacity: state === 'muted' ? 0.35 : 0.45 + (i / leftBars.length) * 0.55,
                  boxShadow: listening || state === 'speaking' ? `0 0 8px ${barColorLeft(i, leftBars.length)}66` : 'none',
                }}
              />
            );
          })}
        </div>

        {/* Central Glowing Gradient Microphone Control */}
        <div className={`relative shrink-0 flex items-center justify-center ${orbSize}`}>
          <span
            className={`absolute inset-0 rounded-full p-[3.5px] ${
              state === 'muted' ? 'aura-orb-ring-muted' : 'aura-orb-ring'
            } ${state === 'processing' ? 'aura-ring-spin' : ''}`}
          >
            <span className="w-full h-full rounded-full block bg-[#080d1a]" />
          </span>

          <button
            type="button"
            onClick={onToggleVoice}
            aria-label={listening ? 'Process current speech' : state === 'speaking' ? 'Interrupt response' : 'Tap to speak'}
            className="relative z-10 w-[calc(100%-10px)] h-[calc(100%-10px)] rounded-full flex items-center justify-center transition-transform duration-150 active:scale-95 cursor-pointer"
            style={{
              background:
                state === 'muted'
                  ? 'radial-gradient(circle at 50% 35%, #23121d 0%, #0d0a12 75%)'
                  : 'radial-gradient(circle at 50% 28%, rgba(56, 189, 248, 0.16) 0%, #0b1326 60%, #070b15 100%)',
              boxShadow: 'inset 0 0 28px rgba(56, 189, 248, 0.14)',
            }}
          >
            {state === 'muted' ? (
              <MicOff className={compact ? 'w-8 h-8 text-rose-400' : 'w-10 h-10 md:w-12 md:h-12 text-rose-400'} strokeWidth={1.6} />
            ) : state === 'speaking' ? (
              <Square className={compact ? 'w-7 h-7 text-violet-300' : 'w-9 h-9 text-violet-300'} strokeWidth={1.7} />
            ) : (
              <Mic
                className={compact ? 'w-8 h-8 text-white' : 'w-10 h-10 md:w-12 md:h-12 text-white'}
                strokeWidth={1.6}
                style={{
                  filter:
                    listening
                      ? 'drop-shadow(0 0 12px rgba(56, 189, 248, 0.85))'
                      : 'drop-shadow(0 0 8px rgba(148, 163, 255, 0.45))',
                }}
              />
            )}
          </button>
        </div>

        {/* Right symmetric violet/purple waveform */}
        <div
          className={`hidden sm:flex items-center justify-start gap-[3px] flex-1 min-w-0 overflow-hidden ${
            compact ? 'max-w-[96px] pl-2' : 'md:gap-[4px] max-w-[260px] pl-2 md:pl-4'
          }`}
          style={{ height: waveHeight }}
          aria-hidden="true"
        >
          {rightBars.map((pct, i) => {
            const h = state === 'muted' ? 6 : Math.max(8, Math.round((pct / 100) * waveHeight));
            return (
              <span
                key={`r-${i}`}
                className={`w-[2.5px] shrink-0 rounded-full origin-center ${animClass}`}
                style={{
                  height: `${h}px`,
                  background: state === 'muted' ? 'rgba(148,163,184,0.22)' : barColorRight(i, rightBars.length),
                  animationDelay: `${(i * 95 + 140) % 900}ms`,
                  opacity: state === 'muted' ? 0.35 : 0.95 - (i / rightBars.length) * 0.52,
                  boxShadow: listening || state === 'speaking' ? `0 0 8px ${barColorRight(i, rightBars.length)}66` : 'none',
                }}
              />
            );
          })}
        </div>
      </div>

      {/* Labels & Controls */}
      <div className="mt-1 space-y-1">
        <div
          className={`${compact ? 'text-base' : 'text-lg md:text-xl'} font-medium tracking-tight`}
          style={{
            color:
              state === 'muted'
                ? '#fda4af'
                : state === 'speaking'
                  ? '#c4b5fd'
                  : '#60a5fa',
          }}
        >
          {stateTitle}
        </div>
        {state === 'idle' && (
          <div className="text-xs text-slate-400">
            <span className="hidden sm:inline">or press </span>
            <kbd className="hidden sm:inline-block px-1.5 py-0.5 rounded bg-slate-800/80 border border-slate-600/40 text-[10px] font-mono text-slate-300">
              Space
            </kbd>
            <span className="sm:hidden">Local CPU Whisper · 0 MiB VRAM</span>
          </div>
        )}
        <p className={`text-xs max-w-xl mx-auto leading-relaxed ${feedbackColor}`}>
          {feedback}
        </p>

        <div className="flex items-center justify-center gap-2 pt-1.5">
          <button
            type="button"
            onClick={onToggleMute}
            className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-[11px] font-medium cursor-pointer transition-colors"
            style={{
              background: state === 'muted' ? 'rgba(244, 63, 94, 0.16)' : 'rgba(15, 23, 42, 0.72)',
              border: `1px solid ${state === 'muted' ? 'rgba(244, 63, 94, 0.42)' : 'rgba(148, 163, 184, 0.18)'}`,
              color: state === 'muted' ? '#fda4af' : '#94a3b8',
            }}
          >
            {state === 'muted' ? <Mic size={12} /> : <MicOff size={12} />}
            {state === 'muted' ? 'Unmute Mic' : 'Mute Mic'}
          </button>
          {state === 'speaking' && onInterrupt && (
            <button
              type="button"
              onClick={onInterrupt}
              className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-[11px] font-medium text-violet-200 bg-violet-500/20 border border-violet-400/40 cursor-pointer"
            >
              <Square size={10} /> Interrupt
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
