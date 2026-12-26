import { useCallback, useMemo } from 'react';
import { useLocation, useNavigate } from 'react-router';
import { AuraShell } from './AuraShell';
import { AuraProvider } from './auraStore';
import type { AuraView } from './types';
import { AgendaView } from './views/AgendaView';
import { AssistantView } from './views/AssistantView';
import { AuditLogView } from './views/AuditLogView';
import { InboxView } from './views/InboxView';
import { IntegrationsView, SettingsView } from './views/IntegrationsSettingsView';
import { IntelligenceView } from './views/IntelligenceView';
import { MemoryView } from './views/MemoryView';
import { OverviewView } from './views/OverviewView';
import { ProjectsView } from './views/ProjectsView';
import { TasksView } from './views/TasksView';

const VIEW_PATHS: Record<AuraView, string> = {
  overview: '/',
  assistant: '/assistant',
  agenda: '/agenda',
  tasks: '/tasks',
  projects: '/projects',
  inbox: '/inbox',
  intelligence: '/intelligence',
  memory: '/memory',
  audit: '/audit',
  integrations: '/integrations',
  settings: '/settings',
};

function pathToView(pathname: string): AuraView {
  const clean = pathname.replace(/\/+$/, '') || '/';
  const match = (Object.entries(VIEW_PATHS) as Array<[AuraView, string]>).find(([, p]) => p === clean);
  return match ? match[0] : 'overview';
}

function AuraWorkspace() {
  const location = useLocation();
  const navigate = useNavigate();

  const activeView = useMemo(() => pathToView(location.pathname), [location.pathname]);

  const handleNavigate = useCallback(
    (view: AuraView) => {
      navigate(VIEW_PATHS[view]);
    },
    [navigate],
  );

  return (
    <AuraShell activeView={activeView} onNavigate={handleNavigate}>
      {activeView === 'overview' && <OverviewView onNavigate={handleNavigate} />}
      {activeView === 'assistant' && <AssistantView />}
      {activeView === 'agenda' && <AgendaView />}
      {activeView === 'tasks' && <TasksView />}
      {activeView === 'projects' && <ProjectsView />}
      {activeView === 'inbox' && <InboxView />}
      {activeView === 'intelligence' && <IntelligenceView onNavigate={handleNavigate} />}
      {activeView === 'memory' && <MemoryView />}
      {activeView === 'audit' && <AuditLogView />}
      {activeView === 'integrations' && <IntegrationsView />}
      {activeView === 'settings' && <SettingsView />}
    </AuraShell>
  );
}

export function AuraApp() {
  return (
    <AuraProvider>
      <AuraWorkspace />
    </AuraProvider>
  );
}
