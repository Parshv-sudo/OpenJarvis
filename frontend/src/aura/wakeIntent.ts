export const DEFAULT_WAKE_PHRASES = ['hey baymax', 'good morning baymax', 'baymax'];
export const FOLLOW_UP_TIMEOUT_MS = 20_000;

export type VoiceInteractionState =
  | 'passive_listening'
  | 'wake_detected'
  | 'active_conversation'
  | 'waiting_for_response'
  | 'processing'
  | 'speaking'
  | 'cooldown';

export type WakeDecision =
  | { kind: 'ignored' }
  | { kind: 'wake' }
  | { kind: 'command'; text: string }
  | { kind: 'morning_briefing' };

type SpeakerSignal = 'primary' | 'other' | 'unknown';

function normalize(text: string): string {
  return text.toLowerCase().replace(/[^\p{L}\p{N}'?]+/gu, ' ').trim().replace(/\s+/g, ' ');
}

function looksLikeRequest(text: string): boolean {
  return /^(?:what|who|where|when|why|how|can|could|would|will|are you|do you|did you|should|please|tell|get|show|check|find|search|open|close|start|stop|mute|unmute|play|pause|read|summari[sz]e|explain|remind|set|add|list|give|help|do)\b/i.test(
    text,
  );
}

export class VoiceInteractionGate {
  private wakePhrases: string[];
  private activeUntil = 0;
  private cooldownUntil = 0;
  private currentState: VoiceInteractionState = 'passive_listening';

  constructor(
    wakePhrases: string[] = DEFAULT_WAKE_PHRASES,
    private readonly followUpTimeoutMs = FOLLOW_UP_TIMEOUT_MS,
  ) {
    this.wakePhrases = this.cleanWakePhrases(wakePhrases);
  }

  get state(): VoiceInteractionState {
    return this.currentState;
  }

  setWakePhrases(phrases: string[]): void {
    this.wakePhrases = this.cleanWakePhrases(phrases);
  }

  isActive(now = Date.now()): boolean {
    return now < this.activeUntil;
  }

  process(
    transcript: string,
    now = Date.now(),
    speaker: SpeakerSignal = 'unknown',
  ): WakeDecision {
    const text = normalize(transcript);
    if (!text) return { kind: 'ignored' };

    this.expire(now);
    if (this.isActive(now)) {
      if (speaker === 'other') return { kind: 'ignored' };
      this.activate(now);
      this.currentState = 'active_conversation';
      const repeatedWake = [...this.wakePhrases]
        .sort((a, b) => b.length - a.length)
        .find((phrase) => text === phrase || text.startsWith(`${phrase} `));
      const followUp = repeatedWake ? text.slice(repeatedWake.length).trim() : text;
      return followUp
        ? { kind: 'command', text: followUp }
        : { kind: 'wake' };
    }

    if (speaker === 'other') return { kind: 'ignored' };

    const phrases = [...this.wakePhrases].sort((a, b) => b.length - a.length);
    for (const phrase of phrases) {
      if (text !== phrase && !text.startsWith(`${phrase} `)) continue;

      const remainder = text.slice(phrase.length).trim();
      if (phrase === 'good morning baymax') {
        this.activate(now);
        return { kind: 'morning_briefing' };
      }
      if (!remainder) {
        this.activate(now);
        return { kind: 'wake' };
      }
      if (looksLikeRequest(remainder)) {
        this.activate(now);
        return { kind: 'command', text: remainder };
      }
      return { kind: 'ignored' };
    }

    return { kind: 'ignored' };
  }

  markProcessing(): void {
    this.currentState = 'processing';
  }

  markSpeaking(): void {
    this.currentState = 'speaking';
  }

  markWaitingForResponse(now = Date.now()): void {
    this.activate(now);
    this.currentState = 'waiting_for_response';
  }

  reset(): void {
    this.activeUntil = 0;
    this.cooldownUntil = 0;
    this.currentState = 'passive_listening';
  }

  expire(now = Date.now()): VoiceInteractionState {
    if (this.activeUntil > 0 && now >= this.activeUntil) {
      this.activeUntil = 0;
      this.cooldownUntil = now + 800;
      this.currentState = 'cooldown';
    } else if (this.currentState === 'cooldown' && now >= this.cooldownUntil) {
      this.currentState = 'passive_listening';
    }
    return this.currentState;
  }

  private activate(now: number): void {
    this.activeUntil = now + this.followUpTimeoutMs;
    this.cooldownUntil = 0;
    this.currentState = 'active_conversation';
  }

  private cleanWakePhrases(phrases: string[]): string[] {
    const cleaned = [...new Set(phrases.map(normalize).filter(Boolean))];
    return cleaned.length > 0 ? cleaned : [...DEFAULT_WAKE_PHRASES];
  }
}
