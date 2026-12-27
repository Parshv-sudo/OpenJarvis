export type AuraView =
  | 'overview'
  | 'assistant'
  | 'agenda'
  | 'tasks'
  | 'projects'
  | 'inbox'
  | 'intelligence'
  | 'memory'
  | 'audit'
  | 'integrations'
  | 'settings';

export type VoiceState =
  | 'idle'
  | 'listening'
  | 'passive_listening'
  | 'wake_detected'
  | 'active_conversation'
  | 'waiting_for_response'
  | 'processing'
  | 'speaking'
  | 'cooldown'
  | 'muted';

export type PriorityLevel = 'urgent' | 'high' | 'normal' | 'low';

export interface AuraStatus {
  engine: string;
  model: string;
  num_ctx: number;
  voice: { device: string; compute_type: string; vram_mib: number };
  vault: {
    initialized: boolean;
    unlock_providers: string[];
    totp_enabled: boolean;
    risky_totp_stepup: boolean;
    windows_hello: string;
  };
  local_only: boolean;
  telemetry_enabled: boolean;
}

export interface AuraTask {
  id: string;
  title: string;
  area: string;
  project?: string;
  priority: PriorityLevel;
  status: 'pending' | 'in_progress' | 'done' | 'overdue';
  due_at_utc: string | null;
  dueLabel?: string;
  recurring?: string;
  postpone_count: number;
  needs_review: boolean;
  progress?: number;
  isLive?: boolean;
}

export interface AuraEvent {
  id: string;
  title: string;
  start: string;
  end: string;
  date: string; // YYYY-MM-DD
  durationMin: number;
  priority: PriorityLevel;
  all_day?: boolean;
  protected?: boolean;
  status: 'upcoming' | 'current' | 'completed';
  source: 'google_calendar' | 'local';
  location?: string;
}

export interface AuraConflict {
  id: string;
  title: string;
  explanation: string;
  eventA: { title: string; time: string };
  eventB: { title: string; time: string };
  suggestedResolution: string;
  options: Array<{ id: string; label: string; detail: string }>;
  resolvedOption?: string;
}

export interface AuraInsight {
  id: string;
  kind: 'observation' | 'recommendation' | 'action';
  severity: 'info' | 'warning' | 'urgent';
  title: string;
  detail: string;
  linkedView?: AuraView;
  status: 'active' | 'deferred' | 'dismissed' | 'scheduled';
  actionLabel?: string;
}

export interface AuraProject {
  id: string;
  name: string;
  description: string;
  progress: number;
  category: string;
  deadlineLabel: string;
  milestones: Array<{ id: string; title: string; done: boolean; due: string }>;
  recentActivity: Array<{ id: string; text: string; time: string }>;
}

export interface AuraEmail {
  id: string;
  sender: string;
  senderEmail: string;
  subject: string;
  receivedAt: string;
  importance: 'high' | 'normal';
  summary: string;
  extractedCommitments: string[];
  detectedDeadline?: string;
  suggestedDraft: string;
  followUpHint?: string;
  sent?: boolean;
  read?: boolean;
}

export interface AuraMemory {
  id: string;
  category: 'preference' | 'pattern' | 'fact' | 'workflow';
  label: string;
  value: string;
  approved: boolean;
  source: string;
  createdAt: string;
  history: string[];
}

export interface AuraAuditEntry {
  id: string;
  action: string;
  timestamp: string;
  trigger: string;
  reason: string;
  dataAccessed: string[];
  status: 'ok' | 'failed' | 'blocked';
  approvalStatus: 'not_required' | 'approved' | 'pending' | 'denied';
  error?: string;
}

export interface AuraIntegration {
  id: string;
  name: string;
  group: 'google' | 'device' | 'local_ai' | 'browser';
  description: string;
  status: 'connected' | 'local_ready' | 'needs_setup' | 'paused';
  permissions: string;
  lastSync?: string;
  detail?: string;
}

export interface AuraMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  timestamp: string;
  route?: 'deterministic' | 'needs_confirm' | 'llm';
  toolsUsed?: string[];
  interrupted?: boolean;
}

export interface ApprovalRequest {
  id: string;
  title: string;
  actionType: string;
  summary: string;
  changes: string[];
  riskLevel: 'high' | 'medium';
  requireStepUpNote?: string;
  onApprove: () => void;
  onDeny?: () => void;
}
