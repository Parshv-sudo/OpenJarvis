/**
 * Local-only stub replacing PostHog analytics.
 * Keeps exported types/functions intact with zero outbound requests.
 */

export interface AnalyticsIdentity {
  enabled: boolean;
  anon_id: string;
  host: string;
  key: string;
  choice_recorded?: boolean;
}

export async function fetchAnalyticsIdentity(): Promise<AnalyticsIdentity> {
  return { enabled: false, anon_id: '', host: '', key: '', choice_recorded: true };
}

export async function saveAnalyticsPreference(_enabled: boolean): Promise<void> {
  // No-op: external analytics removed in this standalone local build.
}

export async function initAnalytics(_force = false): Promise<void> {
  // No-op.
}

export function track(_event: string, _properties: Record<string, unknown> = {}): void {
  // No-op.
}

export function flush(): void {
  // No-op.
}

export function isAnalyticsEnabled(): boolean {
  return false;
}

export function getAnonId(): string {
  return '';
}

export async function hashId(s: string): Promise<string> {
  if (!s) return '';
  try {
    const data = new TextEncoder().encode(s);
    const buf = await crypto.subtle.digest('SHA-256', data);
    return Array.from(new Uint8Array(buf))
      .slice(0, 8)
      .map((b) => b.toString(16).padStart(2, '0'))
      .join('');
  } catch {
    return '';
  }
}

export function detectPlatform(): string {
  return 'web';
}
