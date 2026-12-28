import { beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { api } from '@/services/api';
import { LandingPage } from '@/pages/LandingPage';
import { AuthPage } from '@/pages/AuthPage';
import { DashboardPage } from '@/pages/DashboardPage';
import { AgentsPage } from '@/pages/AgentsPage';
import { PlanningPage } from '@/pages/PlanningPage';
import { IntelligencePage } from '@/pages/IntelligencePage';
import { TestingPage } from '@/pages/TestingPage';
import { SecurityPage } from '@/pages/SecurityPage';
import { DocsPage } from '@/pages/DocsPage';
import { MemoryPage } from '@/pages/MemoryPage';
import { GitPage } from '@/pages/GitPage';
import { DeploymentsPage } from '@/pages/DeploymentsPage';
import { ObservabilityPage } from '@/pages/ObservabilityPage';
import { SettingsPage } from '@/pages/SettingsPage';
import { CommandPalette } from '@/components/CommandPalette';
import { useAppStore } from '@/store/useAppStore';

function renderWithProviders(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('DevMind AI Frontend Core Pages & Store', () => {
  beforeEach(() => {
    cleanup();
    vi.restoreAllMocks();
    vi.spyOn(api, 'get').mockImplementation(async (url: string) => {
      if (url.includes('/projects/dashboard')) {
        return {
          data: {
            total_projects: 1,
            active_projects: 1,
            completed_projects: 0,
            running_workflows: 0,
            active_agents: 0,
            failed_tasks: 0,
            test_success_rate: 100,
            total_tokens: 0,
            estimated_cost_usd: 0,
            recent_activity: [],
          },
        } as any;
      }
      if (url === '/projects') return { data: [] } as any;
      if (url === '/agents/profiles') return { data: { agents: [] } } as any;
      if (url.includes('/agents/executions')) return { data: { executions: [] } } as any;
      if (url.includes('/intelligence/') && url.endsWith('/graph')) {
        return { data: { nodes: [], edges: [], summary: { total_files: 0 } } } as any;
      }
      if (url.includes('/intelligence/') && url.endsWith('/documents')) {
        return { data: { documents: [] } } as any;
      }
      if (url.includes('/docs/') && url.endsWith('/adrs')) return { data: { adrs: [] } } as any;
      if (url.includes('/github/') && url.endsWith('/status')) {
        return { data: { current_branch: 'main', branches: ['main'], changed_files: [], commits: [] } } as any;
      }
      if (url.includes('/github/') && url.endsWith('/diffs')) return { data: { diffs: [] } } as any;
      if (url === '/observability/metrics') {
        return {
          data: {
            llm_request_count: 0,
            total_tokens: 0,
            total_estimated_cost_usd: 0,
            avg_llm_latency_ms: 0,
            avg_agent_duration_ms: 0,
            tool_call_count: 0,
            workflow_success_rate: 0,
            workflow_error_rate: 0,
            provider_breakdown: [],
          },
        } as any;
      }
      if (url === '/observability/traces') return { data: { traces: [] } } as any;
      if (url === '/settings') {
        return {
          data: {
            execution_mode: 'balanced',
            autonomy_mode: 'collaborative',
            preferred_provider: 'gemini',
            preferred_model: '',
            theme: 'light',
            has_gemini_key: false,
            has_openai_key: false,
            has_anthropic_key: false,
            has_groq_key: false,
            has_openrouter_key: false,
            ollama_base_url: 'http://localhost:11434',
            max_tokens_per_workflow: 250000,
            max_cost_usd_per_workflow: 5,
            max_repair_attempts: 3,
            max_execution_seconds: 60,
            data_retention_days: 90,
          },
        } as any;
      }
      return { data: [] } as any;
    });
  });

  it('renders Landing Page with required hero heading and CTAs', () => {
    renderWithProviders(<LandingPage />);
    expect(screen.getByText('Your Autonomous AI Software Engineering Team.')).toBeInTheDocument();
    expect(screen.getAllByText('Start Building').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText('Explore Platform')).toBeInTheDocument();
  });

  it('renders Auth Page with Login, Register, Forgot, and Reset tabs', () => {
    renderWithProviders(<AuthPage />);
    expect(screen.getByText('DevMind AI 2.0')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'login' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'register' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'forgot' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'reset' })).toBeInTheDocument();
  });

  it('renders Command Palette when opened in store', () => {
    act(() => {
      useAppStore.getState().setCommandPaletteOpen(true);
    });
    renderWithProviders(<CommandPalette />);
    expect(screen.getByPlaceholderText('Jump to page or engineering center...')).toBeInTheDocument();
    expect(screen.getByText('Agent Command Center')).toBeInTheDocument();
    act(() => {
      useAppStore.getState().setCommandPaletteOpen(false);
    });
  });

  it('renders Settings Page with all 5 AI provider slots and Test buttons', async () => {
    renderWithProviders(<SettingsPage />);
    expect(screen.getByText('Settings & AI Provider Gateway')).toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: 'Test' }).length).toBe(5);
    expect(screen.getByRole('button', { name: /Save Configuration/i })).toBeInTheDocument();
  });

  it('renders Dashboard, Agents, Observability, and Engineering Centers cleanly', () => {
    act(() => {
      useAppStore.getState().setActiveProjectId('proj-1');
    });

    const pages: Array<[React.ReactElement, string]> = [
      [<DashboardPage key="d" />, 'Create Software Project'],
      [<AgentsPage key="a" />, 'Agent Command Center'],
      [<PlanningPage key="p" />, 'Intelligent Project Planning'],
      [<IntelligencePage key="i" />, 'Repository Intelligence'],
      [<TestingPage key="t" />, 'Testing & Self-Healing Center'],
      [<SecurityPage key="s" />, 'Security & Code Review Center'],
      [<DocsPage key="o" />, 'Documentation Studio'],
      [<MemoryPage key="m" />, 'Memory & Knowledge Center'],
      [<GitPage key="g" />, 'Git & Version Control Center'],
      [<DeploymentsPage key="r" />, 'Deployment Center'],
      [<ObservabilityPage key="b" />, 'AI Observability Center'],
    ];

    for (const [el, heading] of pages) {
      renderWithProviders(el);
      expect(screen.getAllByText(heading).length).toBeGreaterThanOrEqual(1);
      cleanup();
    }
  });
});
