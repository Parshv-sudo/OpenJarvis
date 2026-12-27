import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { apiFetch, getBase, isTauri, synthesizeSpeech, transcribeAudio } from '../lib/api';
import {
  INITIAL_MESSAGES,
  SAMPLE_AUDIT_ENTRIES,
  SAMPLE_CONFLICTS,
  SAMPLE_EMAILS,
  SAMPLE_EVENTS,
  SAMPLE_INSIGHTS,
  SAMPLE_INTEGRATIONS,
  SAMPLE_MEMORIES,
  SAMPLE_PROJECTS,
  SAMPLE_TASKS,
} from './sampleData';
import {
  DEFAULT_WAKE_PHRASES,
  FOLLOW_UP_TIMEOUT_MS,
  VoiceInteractionGate,
} from './wakeIntent';
import type {
  ApprovalRequest,
  AuraAuditEntry,
  AuraConflict,
  AuraEmail,
  AuraEvent,
  AuraInsight,
  AuraIntegration,
  AuraMemory,
  AuraMessage,
  AuraProject,
  AuraStatus,
  AuraTask,
  PriorityLevel,
  VoiceState,
} from './types';

interface AuditReportSummary {
  period: string;
  total_events: number;
  failure_count: number;
  chain_verified: boolean;
  markdown: string;
}

export interface AuraContextValue {
  demoMode: boolean;
  setDemoMode: (v: boolean) => void;
  loading: boolean;
  error: string;
  refreshAll: () => Promise<void>;

  status: AuraStatus | null;
  playbooks: string[];
  auditSummary: AuditReportSummary | null;

  tasks: AuraTask[];
  events: AuraEvent[];
  conflicts: AuraConflict[];
  insights: AuraInsight[];
  projects: AuraProject[];
  emails: AuraEmail[];
  memories: AuraMemory[];
  auditEntries: AuraAuditEntry[];
  integrations: AuraIntegration[];
  messages: AuraMessage[];

  voiceState: VoiceState;
  autoPause: boolean;
  setAutoPause: (v: boolean) => void;
  continuousMode: boolean;
  setContinuousMode: (v: boolean) => void;
  lastTranscript: string;
  voiceFeedback: string;
  voiceFeedbackKind: 'idle' | 'ok' | 'warn' | 'llm';
  wakePhrases: string[];
  setWakePhrases: (phrases: string[]) => void;
  toggleVoice: () => Promise<void>;
  toggleMute: () => void;
  interruptSpeaking: () => void;
  speakText: (rawText: string) => void;

  submitCommand: (text: string, priority?: PriorityLevel) => Promise<{ route: string; intent: string | null; message: string }>;
  addTask: (title: string, priority: PriorityLevel, area?: string, project?: string) => Promise<void>;
  completeTask: (id: string) => Promise<void>;
  postponeTask: (id: string, hours?: number) => Promise<void>;
  updateInsightStatus: (id: string, status: AuraInsight['status']) => void;
  resolveConflict: (conflictId: string, optionId: string) => void;
  sendEmailWithApproval: (emailId: string, draftBody: string) => void;
  approveMemory: (id: string, approved: boolean) => void;
  updateMemoryValue: (id: string, value: string) => void;
  deleteMemory: (id: string) => void;
  addMemory: (label: string, value: string, category: AuraMemory['category']) => void;

  pendingApproval: ApprovalRequest | null;
  requestApproval: (req: Omit<ApprovalRequest, 'id'>) => void;
  closeApproval: (approved: boolean) => void;
  toastBanner: string;
  dismissToast: () => void;
  notificationsCount: number;
}

const AuraContext = createContext<AuraContextValue | null>(null);

const DEMO_STORAGE_KEY = 'aura-demo-mode';
const CONTINUOUS_VOICE_STORAGE_KEY = 'aura-continuous-voice';
const WAKE_PHRASES_STORAGE_KEY = 'aura-wake-phrases';

function nowTime(): string {
  return new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

function hasLocalSpeechBackend(): boolean {
  if (isTauri()) return true;
  try {
    const configuredBase = getBase();
    const target = new URL(
      configuredBase || window.location.origin,
      window.location.href,
    );
    return ['localhost', '127.0.0.1', '::1', '[::1]'].includes(target.hostname);
  } catch {
    return false;
  }
}

export function AuraProvider({ children }: { children: React.ReactNode }) {
  const [demoMode, setDemoModeState] = useState<boolean>(() => {
    try {
      const saved = localStorage.getItem(DEMO_STORAGE_KEY);
      return saved === null ? true : saved === '1';
    } catch {
      return true;
    }
  });

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [status, setStatus] = useState<AuraStatus | null>(null);
  const [playbooks, setPlaybooks] = useState<string[]>([]);
  const [auditSummary, setAuditSummary] = useState<AuditReportSummary | null>(null);
  const [liveTasks, setLiveTasks] = useState<AuraTask[]>([]);

  const [sampleTasks, setSampleTasks] = useState<AuraTask[]>(SAMPLE_TASKS);
  const [events] = useState<AuraEvent[]>(SAMPLE_EVENTS);
  const [conflicts, setConflicts] = useState<AuraConflict[]>(SAMPLE_CONFLICTS);
  const [insights, setInsights] = useState<AuraInsight[]>(SAMPLE_INSIGHTS);
  const [projects] = useState<AuraProject[]>(SAMPLE_PROJECTS);
  const [emails, setEmails] = useState<AuraEmail[]>(SAMPLE_EMAILS);
  const [memories, setMemories] = useState<AuraMemory[]>(SAMPLE_MEMORIES);
  const [sessionAudit, setSessionAudit] = useState<AuraAuditEntry[]>([]);
  const [messages, setMessages] = useState<AuraMessage[]>(INITIAL_MESSAGES);

  // Voice state
  const [voiceState, setVoiceState] = useState<VoiceState>('idle');
  const [autoPause, setAutoPause] = useState(true);
  const [continuousMode, setContinuousModeState] = useState<boolean>(() => {
    try {
      return localStorage.getItem(CONTINUOUS_VOICE_STORAGE_KEY) !== '0';
    } catch {
      return true;
    }
  });
  const [lastTranscript, setLastTranscript] = useState('');
  const [voiceFeedback, setVoiceFeedback] = useState('Ready to assist.');
  const [voiceFeedbackKind, setVoiceFeedbackKind] = useState<'idle' | 'ok' | 'warn' | 'llm'>('idle');
  const [wakePhrases, setWakePhrasesState] = useState<string[]>(() => {
    try {
      const saved = localStorage.getItem(WAKE_PHRASES_STORAGE_KEY);
      const parsed = saved ? JSON.parse(saved) : null;
      return Array.isArray(parsed) && parsed.some((item) => typeof item === 'string' && item.trim())
        ? parsed.filter((item): item is string => typeof item === 'string' && Boolean(item.trim()))
        : DEFAULT_WAKE_PHRASES;
    } catch {
      return DEFAULT_WAKE_PHRASES;
    }
  });
  const wakeGateRef = useRef<VoiceInteractionGate | null>(null);
  if (!wakeGateRef.current) wakeGateRef.current = new VoiceInteractionGate(wakePhrases);

  const [pendingApproval, setPendingApproval] = useState<ApprovalRequest | null>(null);
  const [toastBanner, setToastBanner] = useState('');

  const streamRef = useRef<MediaStream | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const vadTimerRef = useRef<number | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const ttsAudioRef = useRef<HTMLAudioElement | null>(null);
  const ttsUrlRef = useRef<string | null>(null);
  const ttsAbortRef = useRef<AbortController | null>(null);
  const manualCancelRef = useRef(false);
  const conversationActiveRef = useRef(false);
  const continuousRef = useRef(true);
  const mutedRef = useRef(false);
  const resumeTimerRef = useRef<number | null>(null);
  const followUpTimerRef = useRef<number | null>(null);
  const startListeningRef = useRef<(() => Promise<void>) | null>(null);
  const manualTurnRef = useRef(false);
  const captureGenerationRef = useRef(0);

  useEffect(() => {
    continuousRef.current = continuousMode;
  }, [continuousMode]);

  useEffect(() => {
    mutedRef.current = voiceState === 'muted';
  }, [voiceState]);

  const setDemoMode = useCallback((v: boolean) => {
    setDemoModeState(v);
    try {
      localStorage.setItem(DEMO_STORAGE_KEY, v ? '1' : '0');
    } catch {
      // ignore storage failure
    }
  }, []);

  const setWakePhrases = useCallback((phrases: string[]) => {
    const cleaned = [...new Set(phrases.map((phrase) => phrase.trim()).filter(Boolean))];
    const next = cleaned.length > 0 ? cleaned : DEFAULT_WAKE_PHRASES;
    wakeGateRef.current?.setWakePhrases(next);
    setWakePhrasesState(next);
    try {
      localStorage.setItem(WAKE_PHRASES_STORAGE_KEY, JSON.stringify(next));
    } catch {
      // Keep the current session's phrases if browser storage is unavailable.
    }
  }, []);

  const setContinuousMode = useCallback((enabled: boolean) => {
    setContinuousModeState(enabled);
    try {
      localStorage.setItem(CONTINUOUS_VOICE_STORAGE_KEY, enabled ? '1' : '0');
    } catch {
      // The control still applies for this session if storage is unavailable.
    }
  }, []);

  const pushAudit = useCallback((entry: Omit<AuraAuditEntry, 'id' | 'timestamp'>) => {
    setSessionAudit((prev) => [
      {
        ...entry,
        id: `live-aud-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
        timestamp: `Today · ${nowTime()}`,
      },
      ...prev,
    ]);
  }, []);

  const notify = useCallback((msg: string) => {
    setToastBanner(msg);
  }, []);

  const refreshAll = useCallback(async () => {
    setError('');
    try {
      const [sRes, tRes, pbRes, audRes] = await Promise.all([
        apiFetch('/v1/assistant/status'),
        apiFetch('/v1/assistant/tasks?include_done=true'),
        apiFetch('/v1/assistant/browser/playbooks'),
        apiFetch('/v1/assistant/audit/report?period=weekly'),
      ]);
      if (sRes.ok) setStatus(await sRes.json());
      if (tRes.ok) {
        const j = await tRes.json();
        const mapped: AuraTask[] = (j.tasks ?? []).map((t: Record<string, unknown>) => ({
          id: String(t.id),
          title: String(t.title),
          area: String(t.area ?? 'general'),
          project: t.project ? String(t.project) : undefined,
          priority: (['urgent', 'high', 'normal', 'low'].includes(String(t.priority))
            ? String(t.priority)
            : 'normal') as PriorityLevel,
          status: t.status === 'done' ? 'done' : 'pending',
          due_at_utc: t.due_at_utc ? String(t.due_at_utc) : null,
          postpone_count: Number(t.postpone_count ?? 0),
          needs_review: Boolean(t.needs_review),
          isLive: true,
        }));
        setLiveTasks(mapped);
      }
      if (pbRes.ok) {
        const p = await pbRes.json();
        setPlaybooks(p.playbooks ?? []);
      }
      if (audRes.ok) {
        setAuditSummary(await audRes.json());
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to reach local backend (127.0.0.1:8000).');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshAll();
  }, [refreshAll]);

  const clearVad = useCallback(() => {
    if (vadTimerRef.current !== null) {
      window.clearInterval(vadTimerRef.current);
      vadTimerRef.current = null;
    }
    if (audioCtxRef.current) {
      audioCtxRef.current.close().catch(() => {});
      audioCtxRef.current = null;
    }
  }, []);

  const stopMedia = useCallback((cancel = false) => {
    if (resumeTimerRef.current !== null) {
      window.clearTimeout(resumeTimerRef.current);
      resumeTimerRef.current = null;
    }
    if (cancel) {
      captureGenerationRef.current += 1;
      manualCancelRef.current = true;
      conversationActiveRef.current = false;
      manualTurnRef.current = false;
      if (followUpTimerRef.current !== null) {
        window.clearTimeout(followUpTimerRef.current);
        followUpTimerRef.current = null;
      }
      wakeGateRef.current?.reset();
    }
    clearVad();
    try {
      if (recorderRef.current && recorderRef.current.state !== 'inactive') {
        recorderRef.current.stop();
      }
    } catch {
      // ignore
    }
    recorderRef.current = null;
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((tr) => tr.stop());
      streamRef.current = null;
    }
  }, [clearVad]);

  const stopSpeechAudio = useCallback(() => {
    try {
      ttsAbortRef.current?.abort();
    } catch {
      // ignore
    }
    ttsAbortRef.current = null;
    if (ttsAudioRef.current) {
      try {
        ttsAudioRef.current.pause();
        ttsAudioRef.current.src = '';
      } catch {
        // ignore
      }
      ttsAudioRef.current = null;
    }
    if (ttsUrlRef.current) {
      try {
        URL.revokeObjectURL(ttsUrlRef.current);
      } catch {
        // ignore
      }
      ttsUrlRef.current = null;
    }
    try {
      window.speechSynthesis?.cancel();
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => () => {
    stopMedia(true);
    stopSpeechAudio();
  }, [stopMedia, stopSpeechAudio]);

  const scheduleAutoResume = useCallback(() => {
    if (resumeTimerRef.current !== null) {
      window.clearTimeout(resumeTimerRef.current);
      resumeTimerRef.current = null;
    }
    if (!continuousRef.current || !conversationActiveRef.current || mutedRef.current) return;
    // Brief echo guard so speaker output isn't re-transcribed as a new user turn.
    resumeTimerRef.current = window.setTimeout(() => {
      resumeTimerRef.current = null;
      if (continuousRef.current && conversationActiveRef.current && !mutedRef.current) {
        void startListeningRef.current?.();
      }
    }, 350);
  }, []);

  const armConversationTimeout = useCallback(() => {
    if (followUpTimerRef.current !== null) {
      window.clearTimeout(followUpTimerRef.current);
      followUpTimerRef.current = null;
    }
    if (!continuousRef.current) return;
    followUpTimerRef.current = window.setTimeout(() => {
      followUpTimerRef.current = null;
      const state = wakeGateRef.current?.expire(Date.now());
      if (state !== 'cooldown') return;
      setVoiceState('cooldown');
      followUpTimerRef.current = window.setTimeout(() => {
        followUpTimerRef.current = null;
        wakeGateRef.current?.expire(Date.now() + 1);
        if (continuousRef.current && !mutedRef.current) {
          setVoiceState('passive_listening');
        } else {
          setVoiceState('idle');
        }
      }, 800);
    }, FOLLOW_UP_TIMEOUT_MS + 10);
  }, []);

  const finishSpeaking = useCallback(() => {
    wakeGateRef.current?.markWaitingForResponse();
    setVoiceState(continuousRef.current ? 'waiting_for_response' : 'idle');
    armConversationTimeout();
    scheduleAutoResume();
  }, [armConversationTimeout, scheduleAutoResume]);

  const speakWithOsFallback = useCallback((clean: string) => {
    if (typeof window === 'undefined' || !('speechSynthesis' in window)) {
      finishSpeaking();
      return;
    }
    try {
      const synth = window.speechSynthesis;
      synth.cancel();
      const utter = new SpeechSynthesisUtterance(clean);
      const voices = synth.getVoices();
      const localEnVoices = voices.filter((v) => v.localService && v.lang.toLowerCase().startsWith('en'));
      const preferred =
        localEnVoices.find((v) => /natural|neural|aria|jenny|sonia|ryan|mark/i.test(v.name)) ??
        localEnVoices[0] ??
        voices.find((v) => v.localService);
      if (preferred) utter.voice = preferred;
      utter.rate = 0.98;
      utter.pitch = 1.0;
      const doneSpeaking = finishSpeaking;
      utter.onstart = () => setVoiceState('speaking');
      utter.onend = doneSpeaking;
      utter.onerror = doneSpeaking;
      wakeGateRef.current?.markSpeaking();
      setVoiceState('speaking');
      synth.speak(utter);
    } catch {
      finishSpeaking();
    }
  }, [finishSpeaking]);

  const speakText = useCallback((rawText: string) => {
    const clean = rawText
      .replace(/[`*_#>-]+/g, ' ')
      .replace(/·/g, ', ')
      .replace(/\s+/g, ' ')
      .trim();
    if (!clean) {
      finishSpeaking();
      return;
    }
    stopSpeechAudio();
    const ctrl = new AbortController();
    ttsAbortRef.current = ctrl;
    wakeGateRef.current?.markSpeaking();
    setVoiceState('speaking');
    // Prefer local CPU Piper VCTK Great Britain p304 via /v1/speech/synthesize.
    synthesizeSpeech(clean, { voiceId: 'p304', signal: ctrl.signal })
      .then((blob) => {
        if (ctrl.signal.aborted || mutedRef.current) return;
        const url = URL.createObjectURL(blob);
        ttsUrlRef.current = url;
        const audio = new Audio(url);
        ttsAudioRef.current = audio;
        const done = () => {
          stopSpeechAudio();
          finishSpeaking();
        };
        audio.onended = done;
        audio.onerror = done;
        void audio.play().catch(() => {
          stopSpeechAudio();
          speakWithOsFallback(clean);
        });
      })
      .catch(() => {
        if (ctrl.signal.aborted) return;
        speakWithOsFallback(clean);
      });
  }, [finishSpeaking, speakWithOsFallback, stopSpeechAudio]);

  const requestApproval = useCallback((req: Omit<ApprovalRequest, 'id'>) => {
    setPendingApproval({ ...req, id: `apr-${Date.now()}` });
  }, []);

  const closeApproval = useCallback(
    (approved: boolean) => {
      if (!pendingApproval) return;
      const current = pendingApproval;
      setPendingApproval(null);
      if (approved) {
        current.onApprove();
        pushAudit({
          action: current.actionType,
          trigger: 'User approval modal',
          reason: current.title,
          dataAccessed: current.changes,
          status: 'ok',
          approvalStatus: 'approved',
        });
      } else {
        current.onDeny?.();
        pushAudit({
          action: current.actionType,
          trigger: 'User approval modal',
          reason: `Denied: ${current.title}`,
          dataAccessed: [],
          status: 'blocked',
          approvalStatus: 'denied',
        });
        notify(`Cancelled: ${current.title}`);
      }
    },
    [pendingApproval, pushAudit, notify],
  );

  const addTask = useCallback(
    async (title: string, priority: PriorityLevel, area = 'general', project?: string) => {
      const clean = title.trim();
      if (!clean) return;
      try {
        const res = await apiFetch('/v1/assistant/tasks', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ title: clean, priority, area, project: project ?? '' }),
        });
        if (res.ok) {
          pushAudit({
            action: 'tasks.create',
            trigger: 'User input',
            reason: `Saved task "${clean}" locally`,
            dataAccessed: ['tasks.db'],
            status: 'ok',
            approvalStatus: 'not_required',
          });
          await refreshAll();
          notify(`Task added locally: ${clean}`);
          return;
        }
      } catch {
        // Fallback to session preview only when backend unreachable
      }
      if (demoMode) {
        setSampleTasks((prev) => [
          {
            id: `demo-tk-${Date.now()}`,
            title: clean,
            area,
            project,
            priority,
            status: 'pending',
            due_at_utc: null,
            dueLabel: 'Added in session',
            postpone_count: 0,
            needs_review: false,
          },
          ...prev,
        ]);
        notify(`Task queued (preview): ${clean}`);
      }
    },
    [demoMode, notify, pushAudit, refreshAll],
  );

  const completeTask = useCallback(
    async (id: string) => {
      const liveMatch = liveTasks.find((t) => t.id === id);
      if (liveMatch) {
        const res = await apiFetch(`/v1/assistant/tasks/${id}/done`, { method: 'POST' });
        if (res.ok) {
          pushAudit({
            action: 'tasks.complete',
            trigger: 'User click',
            reason: `Completed "${liveMatch.title}"`,
            dataAccessed: [`task:${id}`],
            status: 'ok',
            approvalStatus: 'not_required',
          });
          await refreshAll();
        }
        return;
      }
      setSampleTasks((prev) =>
        prev.map((t) => (t.id === id ? { ...t, status: 'done', progress: 100 } : t)),
      );
      notify('Task marked complete.');
    },
    [liveTasks, notify, pushAudit, refreshAll],
  );

  const postponeTask = useCallback(
    async (id: string, hours = 24) => {
      const liveMatch = liveTasks.find((t) => t.id === id);
      if (liveMatch) {
        const res = await apiFetch(`/v1/assistant/tasks/${id}/postpone`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ hours }),
        });
        if (res.ok) {
          pushAudit({
            action: 'tasks.postpone',
            trigger: 'User click',
            reason: `Postponed "${liveMatch.title}" by ${hours}h`,
            dataAccessed: [`task:${id}`],
            status: 'ok',
            approvalStatus: 'not_required',
          });
          await refreshAll();
        }
        return;
      }
      setSampleTasks((prev) =>
        prev.map((t) => {
          if (t.id !== id) return t;
          const nextCount = t.postpone_count + 1;
          return {
            ...t,
            postpone_count: nextCount,
            needs_review: nextCount >= 3,
            dueLabel: `Postponed +${hours}h`,
          };
        }),
      );
      notify(`Postponed by ${hours}h.`);
    },
    [liveTasks, notify, pushAudit, refreshAll],
  );

  const submitCommand = useCallback(
    async (raw: string, priority: PriorityLevel = 'normal') => {
      const text = raw.trim();
      if (!text) return { route: 'idle', intent: null, message: '' };

      setLastTranscript(text);
      setVoiceState('processing');
      setVoiceFeedback('Processing your request...');
      setVoiceFeedbackKind('llm');

      setMessages((prev) => [
        ...prev,
        { id: `u-${Date.now()}`, role: 'user', content: text, timestamp: nowTime() },
      ]);

      try {
        const res = await apiFetch('/v1/assistant/voice/route', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ text }),
        });
        if (res.ok) {
          const data = (await res.json()) as {
            route: 'deterministic' | 'needs_confirm' | 'llm';
            intent: string | null;
            message: string;
          };

          if (data.route === 'needs_confirm') {
            setVoiceState('idle');
            setVoiceFeedback(data.message);
            setVoiceFeedbackKind('warn');
            pushAudit({
              action: `voice.block (${data.intent ?? 'risky'})`,
              trigger: 'Voice / Command bar',
              reason: 'Blocked risky action from voice-only execution',
              dataAccessed: ['approval_gate'],
              status: 'blocked',
              approvalStatus: 'pending',
            });
            setMessages((prev) => [
              ...prev,
              {
                id: `a-${Date.now()}`,
                role: 'assistant',
                content: data.message,
                timestamp: nowTime(),
                route: 'needs_confirm',
                toolsUsed: ['approval_gate'],
              },
            ]);
            return data;
          }

          if (data.route === 'deterministic') {
            setVoiceFeedback(data.message);
            setVoiceFeedbackKind('ok');
            if (data.intent === 'mute_mic') {
              stopMedia(true);
              try { window.speechSynthesis?.cancel(); } catch { /* ignore */ }
              setVoiceState('muted');
            } else if (data.intent === 'unmute_mic') {
              setVoiceState('idle');
              speakText('Microphone ready.');
            } else {
              speakText(data.message);
            }
            pushAudit({
              action: `voice.route (${data.intent ?? 'local'})`,
              trigger: 'Voice / Command bar',
              reason: 'Handled deterministically without calling Ollama',
              dataAccessed: ['tasks.db'],
              status: 'ok',
              approvalStatus: 'not_required',
            });
            setMessages((prev) => [
              ...prev,
              {
                id: `a-${Date.now()}`,
                role: 'assistant',
                content: data.message,
                timestamp: nowTime(),
                route: 'deterministic',
                toolsUsed: data.intent ? [data.intent] : ['router'],
              },
            ]);
            return data;
          }

          // Otherwise call local /v1/chat/completions with an explicit timeout so cold loads never hang silently.
          const modelName = status?.model ?? 'qwen3.5:4b';
          setVoiceFeedback(`“${text}” → Asking local ${modelName} (first run may take ~1 min to load)...`);
          setVoiceFeedbackKind('llm');
          try {
            const llmRes = await apiFetch('/v1/chat/completions', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              signal: AbortSignal.timeout(120_000),
              body: JSON.stringify({
                model: modelName,
                messages: [
                  {
                    role: 'system',
                    content:
                      'You are BayMax, a calm, warm, sharp personal assistant speaking aloud to Parshv. ' +
                      'Reply in 1 to 2 natural, conversational sentences unless asked for detail. ' +
                      'Sound human and concise — never robotic or formal. Never recite timezone offsets ' +
                      'like UTC+5:30, markdown formatting, or boilerplate unless explicitly asked.',
                  },
                  { role: 'user', content: text },
                ],
                stream: false,
              }),
            });
            if (llmRes.ok) {
              const llmJson = await llmRes.json();
              const reply = String(
                llmJson?.choices?.[0]?.message?.content ??
                  'Local model returned an empty response.',
              ).trim();
              const preview = reply.length > 220 ? `${reply.slice(0, 220)}…` : reply;
              setVoiceFeedback(preview);
              setVoiceFeedbackKind('ok');
              speakText(reply);
              setMessages((prev) => [
                ...prev,
                {
                  id: `a-${Date.now()}`,
                  role: 'assistant',
                  content: reply,
                  timestamp: nowTime(),
                  route: 'llm',
                  toolsUsed: [`ollama:${modelName}`],
                },
              ]);
              return { route: 'llm', intent: null, message: reply };
            }
            const errBody = await llmRes.text().catch(() => llmRes.statusText);
            throw new Error(`LLM HTTP ${llmRes.status}: ${errBody.slice(0, 140)}`);
          } catch (llmErr) {
            const errMsg = llmErr instanceof Error ? llmErr.message : 'Local model timed out.';
            setVoiceState('idle');
            setVoiceFeedback(`Local ${modelName} error: ${errMsg}`);
            setVoiceFeedbackKind('warn');
            pushAudit({
              action: 'llm.chat',
              trigger: 'Voice / Command bar',
              reason: `Local inference failed for "${text.slice(0, 40)}"`,
              dataAccessed: [`ollama:${modelName}`],
              status: 'failed',
              approvalStatus: 'not_required',
              error: errMsg,
            });
            setMessages((prev) => [
              ...prev,
              {
                id: `a-${Date.now()}`,
                role: 'assistant',
                content: `${data.message} (Error: ${errMsg}) You can also add “${text}” (${priority}) to Tasks.`,
                timestamp: nowTime(),
                route: 'llm',
                toolsUsed: ['local_router'],
              },
            ]);
            return { route: 'error', intent: null, message: errMsg };
          }
        }
      } catch (err) {
        const msg = err instanceof Error ? err.message : 'Local backend unreachable.';
        setVoiceState('idle');
        setVoiceFeedback(msg);
        setVoiceFeedbackKind('warn');
        pushAudit({
          action: 'voice.route',
          trigger: 'Voice / Command bar',
          reason: 'Failed contacting local server',
          dataAccessed: [],
          status: 'failed',
          approvalStatus: 'not_required',
          error: msg,
        });
        return { route: 'error', intent: null, message: msg };
      }
      setVoiceState('idle');
      return { route: 'idle', intent: null, message: '' };
    },
    [pushAudit, speakText, status?.model, stopMedia],
  );

  const generateMorningBriefing = useCallback(async (transcript: string) => {
    setLastTranscript(transcript);
    setVoiceState('processing');
    setVoiceFeedback('Preparing your morning briefing locally...');
    setVoiceFeedbackKind('llm');
    setMessages((prev) => [
      ...prev,
      { id: `u-${Date.now()}`, role: 'user', content: transcript, timestamp: nowTime() },
    ]);

    try {
      const res = await apiFetch('/api/digest/generate', { method: 'POST' });
      if (!res.ok) {
        const detail = await res.text().catch(() => res.statusText);
        throw new Error(`Morning briefing failed (${res.status}): ${detail.slice(0, 160)}`);
      }
      const data = (await res.json()) as { text?: string };
      const reply = data.text?.trim();
      if (!reply) throw new Error('Morning briefing returned no text.');

      setVoiceFeedback(reply.length > 220 ? `${reply.slice(0, 220)}…` : reply);
      setVoiceFeedbackKind('ok');
      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: 'assistant',
          content: reply,
          timestamp: nowTime(),
          route: 'deterministic',
          toolsUsed: ['morning_digest'],
        },
      ]);
      pushAudit({
        action: 'morning_digest.generate',
        trigger: 'Voice wake phrase',
        reason: 'Direct “Good Morning BayMax” address started the existing local digest workflow',
        dataAccessed: ['morning_digest'],
        status: 'ok',
        approvalStatus: 'not_required',
      });
      speakText(reply);
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Morning briefing failed.';
      setVoiceState('idle');
      setVoiceFeedback(message);
      setVoiceFeedbackKind('warn');
      pushAudit({
        action: 'morning_digest.generate',
        trigger: 'Voice wake phrase',
        reason: 'The local morning digest workflow failed',
        dataAccessed: ['morning_digest'],
        status: 'failed',
        approvalStatus: 'not_required',
        error: message,
      });
    }
  }, [pushAudit, speakText]);

  const toggleMute = useCallback(() => {
    if (voiceState === 'muted') {
      wakeGateRef.current?.reset();
      setVoiceState('idle');
      setVoiceFeedback('Ready to assist.');
      setVoiceFeedbackKind('idle');
      if (continuousRef.current) {
        conversationActiveRef.current = true;
        window.setTimeout(() => void startListeningRef.current?.(), 0);
      }
    } else {
      stopMedia(true);
      stopSpeechAudio();
      setVoiceState('muted');
      setVoiceFeedback('Microphone muted · Capture stopped.');
      setVoiceFeedbackKind('warn');
    }
  }, [stopMedia, stopSpeechAudio, voiceState]);

  const interruptSpeaking = useCallback(() => {
    if (resumeTimerRef.current !== null) {
      window.clearTimeout(resumeTimerRef.current);
      resumeTimerRef.current = null;
    }
    stopSpeechAudio();
    if (voiceState === 'speaking') {
      wakeGateRef.current?.markWaitingForResponse();
      setVoiceState(continuousRef.current ? 'waiting_for_response' : 'idle');
      setVoiceFeedback('Response interrupted · You can continue speaking.');
      setVoiceFeedbackKind('idle');
      armConversationTimeout();
      scheduleAutoResume();
      setMessages((prev) =>
        prev.map((m, i) => (i === prev.length - 1 && m.role === 'assistant' ? { ...m, interrupted: true } : m)),
      );
    }
  }, [armConversationTimeout, scheduleAutoResume, stopSpeechAudio, voiceState]);

  const startListening = useCallback(async () => {
    if (mutedRef.current) return;
    if (continuousRef.current && !manualTurnRef.current && !hasLocalSpeechBackend()) {
      conversationActiveRef.current = false;
      setVoiceState('idle');
      setVoiceFeedback('Passive wake detection is disabled because the configured speech service is not local.');
      setVoiceFeedbackKind('warn');
      return;
    }
    try {
      if (!navigator.mediaDevices?.getUserMedia) {
        setVoiceFeedback('Microphone API unavailable — use text input or Spacebar command.');
        setVoiceFeedbackKind('warn');
        return;
      }
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (mutedRef.current || (!continuousRef.current && !manualTurnRef.current)) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      streamRef.current = stream;
      chunksRef.current = [];
      manualCancelRef.current = false;
      conversationActiveRef.current = true;
      const active = wakeGateRef.current?.isActive() ?? false;
      setVoiceState(active ? 'active_conversation' : 'passive_listening');
      setVoiceFeedback(
        active
          ? 'BayMax is listening for a follow-up.'
          : 'Monitoring locally for a wake phrase. Ordinary conversation stays private and silent.',
      );
      setVoiceFeedbackKind(active ? 'llm' : 'idle');

      if (typeof MediaRecorder !== 'undefined') {
        const rec = new MediaRecorder(stream);
        recorderRef.current = rec;
        rec.ondataavailable = (ev) => {
          if (ev.data.size > 0) chunksRef.current.push(ev.data);
        };
        rec.onstop = async () => {
          clearVad();
          const captureGeneration = captureGenerationRef.current;
          const cancelled = manualCancelRef.current;
          manualCancelRef.current = false;
          const manualTurn = manualTurnRef.current;
          manualTurnRef.current = false;
          const blob = new Blob(chunksRef.current, { type: rec.mimeType || 'audio/webm' });
          chunksRef.current = [];
          stream.getTracks().forEach((tr) => tr.stop());
          streamRef.current = null;
          recorderRef.current = null;

          if (cancelled) {
            scheduleAutoResume();
            return;
          }
          if (blob.size < 400) {
            setVoiceState(continuousRef.current ? 'passive_listening' : 'idle');
            setVoiceFeedback(
              continuousRef.current
                ? 'Listening locally for a wake phrase.'
                : 'No speech detected · Tap to speak again.',
            );
            setVoiceFeedbackKind('idle');
            if (!continuousRef.current) conversationActiveRef.current = false;
            scheduleAutoResume();
            return;
          }
          setVoiceFeedback('Checking the local transcript for direct address...');
          try {
            const res = await transcribeAudio(blob);
            if (
              captureGeneration !== captureGenerationRef.current ||
              mutedRef.current ||
              (!continuousRef.current && !manualTurn)
            ) {
              return;
            }
            if (res.text?.trim()) {
              const transcript = res.text.trim();
              const gate = wakeGateRef.current;
              let decision = gate?.process(transcript) ?? { kind: 'ignored' as const };
              if (manualTurn && decision.kind === 'ignored') {
                decision = { kind: 'command', text: transcript };
              }
              if (decision.kind === 'ignored') {
                const state = gate?.state;
                setVoiceState(
                  state === 'cooldown'
                    ? 'cooldown'
                    : continuousRef.current
                      ? 'passive_listening'
                      : 'idle',
                );
                setVoiceFeedback('No wake phrase detected · BayMax stayed silent.');
                setVoiceFeedbackKind('idle');
                scheduleAutoResume();
                return;
              }

              gate?.markProcessing();
              setVoiceState('wake_detected');
              if (decision.kind === 'wake') {
                setVoiceFeedback('BayMax is ready for your request.');
                speakText("I'm here.");
                return;
              }
              if (decision.kind === 'morning_briefing') {
                await generateMorningBriefing(transcript);
                if (gate?.state === 'processing') {
                  gate.markWaitingForResponse();
                  setVoiceState('waiting_for_response');
                  armConversationTimeout();
                }
                return;
              }

              await submitCommand(decision.text);
              if (gate?.state === 'processing') {
                gate.markWaitingForResponse();
                setVoiceState(continuousRef.current ? 'waiting_for_response' : 'idle');
                armConversationTimeout();
              }
            } else {
              setVoiceState(continuousRef.current ? 'passive_listening' : 'idle');
              setVoiceFeedback('No speech detected · BayMax stayed silent.');
              setVoiceFeedbackKind('idle');
              if (!continuousRef.current) conversationActiveRef.current = false;
              scheduleAutoResume();
            }
          } catch (err) {
            const msg = err instanceof Error ? err.message : 'Transcription failed.';
            setVoiceState(continuousRef.current ? 'passive_listening' : 'idle');
            setVoiceFeedback(`STT error: ${msg}`);
            setVoiceFeedbackKind('warn');
            conversationActiveRef.current = continuousRef.current;
            pushAudit({
              action: 'speech.transcribe',
              trigger: 'Microphone orb',
              reason: 'Local CPU Whisper transcription failed',
              dataAccessed: ['faster-whisper'],
              status: 'failed',
              approvalStatus: 'not_required',
              error: msg,
            });
            scheduleAutoResume();
          }
        };
        rec.start();

        // Hands-free local silence detection (Web Audio API AnalyserNode, RAM-only, 0 MiB VRAM).
        const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
        if (AudioCtx) {
          const ctx = new AudioCtx();
          audioCtxRef.current = ctx;
          const src = ctx.createMediaStreamSource(stream);
          const analyser = ctx.createAnalyser();
          analyser.fftSize = 512;
          src.connect(analyser);
          const buf = new Uint8Array(analyser.fftSize);
          let speechStarted = false;
          let silenceMs = 0;
          let totalMs = 0;
          vadTimerRef.current = window.setInterval(() => {
            if (rec.state !== 'recording') {
              clearVad();
              return;
            }
            analyser.getByteTimeDomainData(buf);
            let sum = 0;
            for (let i = 0; i < buf.length; i++) {
              const v = (buf[i] - 128) / 128;
              sum += v * v;
            }
            const rms = Math.sqrt(sum / buf.length);
            totalMs += 80;
            if (rms > 0.022) {
              speechStarted = true;
              silenceMs = 0;
            } else if (speechStarted && rms < 0.015) {
              silenceMs += 80;
            }
            // Auto-submit after ~1.1s pause, or cap at 20s max utterance / 12s dead air.
            if ((speechStarted && silenceMs >= 1100) || totalMs >= 20000) {
              clearVad();
              if (rec.state === 'recording') rec.stop();
            } else if (!speechStarted && totalMs >= 12000) {
              manualCancelRef.current = true;
              conversationActiveRef.current = continuousRef.current;
              clearVad();
              if (rec.state === 'recording') rec.stop();
              setVoiceState(continuousRef.current ? 'passive_listening' : 'idle');
              setVoiceFeedback(
                continuousRef.current
                  ? 'Listening locally for a wake phrase.'
                  : 'No speech heard — tap the orb when ready.',
              );
              setVoiceFeedbackKind('idle');
            }
          }, 80);
        }
      }
    } catch (err) {
      const name = err instanceof DOMException ? err.name : 'Error';
      const detail =
        name === 'NotAllowedError' || name === 'PermissionDeniedError'
          ? 'Microphone blocked in browser site settings for http://127.0.0.1:8000 — set Microphone to Allow and reload.'
          : name === 'NotFoundError'
            ? 'No microphone device found.'
            : name === 'NotReadableError'
              ? 'Microphone is busy or used by another app.'
              : err instanceof Error
                ? err.message
                : 'Microphone error.';
      conversationActiveRef.current = false;
      setVoiceState('idle');
      setVoiceFeedback(`${detail} (${name})`);
      setVoiceFeedbackKind('warn');
    }
  }, [
    armConversationTimeout,
    clearVad,
    generateMorningBriefing,
    pushAudit,
    scheduleAutoResume,
    speakText,
    submitCommand,
  ]);

  useEffect(() => {
    startListeningRef.current = startListening;
  }, [startListening]);

  useEffect(() => {
    if (!continuousMode) {
      conversationActiveRef.current = false;
      stopMedia(true);
      if (!mutedRef.current) setVoiceState('idle');
      return;
    }
    if (!mutedRef.current && !streamRef.current && !recorderRef.current) {
      conversationActiveRef.current = true;
      window.setTimeout(() => void startListeningRef.current?.(), 0);
    }
  }, [continuousMode, stopMedia]);

  const toggleVoice = useCallback(async () => {
    if (voiceState === 'muted') return;
    if (voiceState === 'speaking') {
      interruptSpeaking();
      return;
    }
    if (voiceState === 'processing' || voiceState === 'wake_detected') return;
    if (
      voiceState === 'listening' ||
      voiceState === 'passive_listening' ||
      voiceState === 'active_conversation' ||
      voiceState === 'waiting_for_response' ||
      voiceState === 'cooldown'
    ) {
      manualTurnRef.current = true;
      conversationActiveRef.current = continuousRef.current;
      const rec = recorderRef.current;
      if (rec && rec.state !== 'inactive') {
        clearVad();
        rec.stop();
        return;
      }
      if (continuousRef.current) {
        await startListening();
        return;
      }
      stopMedia(true);
      setVoiceState('idle');
      setVoiceFeedback('Ready to assist.');
      setVoiceFeedbackKind('idle');
      return;
    }
    manualTurnRef.current = true;
    await startListening();
  }, [clearVad, interruptSpeaking, startListening, stopMedia, voiceState]);

  const updateInsightStatus = useCallback(
    (id: string, next: AuraInsight['status']) => {
      setInsights((prev) => prev.map((it) => (it.id === id ? { ...it, status: next } : it)));
      notify(`Insight marked ${next}.`);
    },
    [notify],
  );

  const resolveConflict = useCallback(
    (conflictId: string, optionId: string) => {
      const cf = conflicts.find((c) => c.id === conflictId);
      const opt = cf?.options.find((o) => o.id === optionId);
      if (!cf || !opt) return;
      requestApproval({
        title: `Approve schedule update: ${opt.label}`,
        actionType: 'calendar.reschedule',
        summary: cf.explanation,
        changes: [
          `Keep: ${cf.eventA.title} (${cf.eventA.time})`,
          `Action: ${opt.label}`,
          `Detail: ${opt.detail}`,
        ],
        riskLevel: 'high',
        requireStepUpNote: 'Consequential calendar changes require explicit confirmation.',
        onApprove: () => {
          setConflicts((prev) =>
            prev.map((c) => (c.id === conflictId ? { ...c, resolvedOption: opt.label } : c)),
          );
          notify(`Confirmed: ${opt.label}`);
        },
      });
    },
    [conflicts, notify, requestApproval],
  );

  const sendEmailWithApproval = useCallback(
    (emailId: string, draftBody: string) => {
      const email = emails.find((e) => e.id === emailId);
      if (!email) return;
      requestApproval({
        title: `Send email reply to ${email.sender}`,
        actionType: 'gmail.send',
        summary: `Re: ${email.subject}`,
        changes: [
          `To: ${email.senderEmail}`,
          `Draft length: ${draftBody.length} characters`,
          'Explicit non-voice approval enforced before transmission.',
        ],
        riskLevel: 'high',
        requireStepUpNote: 'Fresh confirmation required before sending outgoing mail.',
        onApprove: () => {
          setEmails((prev) =>
            prev.map((e) =>
              e.id === emailId ? { ...e, sent: true, suggestedDraft: draftBody, read: true } : e,
            ),
          );
          notify(`Approved & queued reply to ${email.sender}.`);
        },
      });
    },
    [emails, notify, requestApproval],
  );

  const approveMemory = useCallback(
    (id: string, approved: boolean) => {
      const target = memories.find((m) => m.id === id);
      if (!target) return;
      if (approved) {
        requestApproval({
          title: `Save memory: ${target.label}`,
          actionType: 'memory.approve',
          summary: target.value,
          changes: [`Category: ${target.category}`, 'Persists in selective long-term memory'],
          riskLevel: 'medium',
          onApprove: () => {
            setMemories((prev) =>
              prev.map((m) =>
                m.id === id
                  ? { ...m, approved: true, history: [...m.history, `Approved today at ${nowTime()}`] }
                  : m,
              ),
            );
            notify(`Memory approved: ${target.label}`);
          },
        });
      } else {
        setMemories((prev) =>
          prev.map((m) =>
            m.id === id ? { ...m, approved: false, history: [...m.history, `Paused at ${nowTime()}`] } : m,
          ),
        );
      }
    },
    [memories, notify, requestApproval],
  );

  const updateMemoryValue = useCallback(
    (id: string, value: string) => {
      setMemories((prev) =>
        prev.map((m) =>
          m.id === id ? { ...m, value, history: [...m.history, `Edited today at ${nowTime()}`] } : m,
        ),
      );
      notify('Memory updated.');
    },
    [notify],
  );

  const deleteMemory = useCallback(
    (id: string) => {
      const target = memories.find((m) => m.id === id);
      if (!target) return;
      requestApproval({
        title: `Delete memory: ${target.label}`,
        actionType: 'memory.delete',
        summary: 'Removes this entry from AURA long-term memory.',
        changes: [target.value],
        riskLevel: 'medium',
        onApprove: () => {
          setMemories((prev) => prev.filter((m) => m.id !== id));
          notify(`Deleted memory: ${target.label}`);
        },
      });
    },
    [memories, notify, requestApproval],
  );

  const addMemory = useCallback(
    (label: string, value: string, category: AuraMemory['category']) => {
      requestApproval({
        title: `Add new memory: ${label}`,
        actionType: 'memory.create',
        summary: value,
        changes: [`Category: ${category}`, 'Requires explicit Tier-3 approval'],
        riskLevel: 'medium',
        onApprove: () => {
          setMemories((prev) => [
            {
              id: `mem-${Date.now()}`,
              category,
              label,
              value,
              approved: true,
              source: 'User Created',
              createdAt: 'Today',
              history: [`Created & approved today at ${nowTime()}`],
            },
            ...prev,
          ]);
          notify(`Memory saved: ${label}`);
        },
      });
    },
    [notify, requestApproval],
  );

  const tasks = useMemo(() => {
    if (!demoMode) return liveTasks;
    return [...liveTasks, ...sampleTasks];
  }, [demoMode, liveTasks, sampleTasks]);

  const auditEntries = useMemo(() => {
    if (!demoMode) return sessionAudit;
    return [...sessionAudit, ...SAMPLE_AUDIT_ENTRIES];
  }, [demoMode, sessionAudit]);

  const integrations = useMemo<AuraIntegration[]>(() => {
    return SAMPLE_INTEGRATIONS.map((item) => {
      if (item.id === 'int-ollama' && status) {
        return {
          ...item,
          status: 'connected',
          description: `Local inference running ${status.model} at JARVIS_NUM_CTX=${status.num_ctx}. Cloud fallback disabled.`,
          lastSync: 'Online · Local Only',
        };
      }
      if (item.id === 'int-whisper' && status) {
        return {
          ...item,
          status: 'local_ready',
          description: `RAM-only audio transcription on ${status.voice.device.toUpperCase()} (${status.voice.compute_type}, ${status.voice.vram_mib} MiB VRAM).`,
        };
      }
      return item;
    });
  }, [status]);

  const notificationsCount = useMemo(() => {
    const activeConflicts = demoMode ? conflicts.filter((c) => !c.resolvedOption).length : 0;
    const unreadEmails = demoMode ? emails.filter((e) => !e.read).length : 0;
    const pendingMem = demoMode ? memories.filter((m) => !m.approved).length : 0;
    return activeConflicts + unreadEmails + pendingMem;
  }, [conflicts, demoMode, emails, memories]);

  const value: AuraContextValue = {
    demoMode,
    setDemoMode,
    loading,
    error,
    refreshAll,
    status,
    playbooks,
    auditSummary,
    tasks,
    events: demoMode ? events : [],
    conflicts: demoMode ? conflicts : [],
    insights: demoMode ? insights : [],
    projects: demoMode ? projects : [],
    emails: demoMode ? emails : [],
    memories: demoMode ? memories : [],
    auditEntries,
    integrations,
    messages,
    voiceState,
    autoPause,
    setAutoPause,
    continuousMode,
    setContinuousMode,
    lastTranscript,
    voiceFeedback,
    voiceFeedbackKind,
    wakePhrases,
    setWakePhrases,
    toggleVoice,
    toggleMute,
    interruptSpeaking,
    speakText,
    submitCommand,
    addTask,
    completeTask,
    postponeTask,
    updateInsightStatus,
    resolveConflict,
    sendEmailWithApproval,
    approveMemory,
    updateMemoryValue,
    deleteMemory,
    addMemory,
    pendingApproval,
    requestApproval,
    closeApproval,
    toastBanner,
    dismissToast: () => setToastBanner(''),
    notificationsCount,
  };

  return <AuraContext.Provider value={value}>{children}</AuraContext.Provider>;
}

export function useAura() {
  const ctx = useContext(AuraContext);
  if (!ctx) throw new Error('useAura must be used inside AuraProvider');
  return ctx;
}
