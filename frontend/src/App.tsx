import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MotionConfig } from 'framer-motion';
import { AppShell } from '@/layouts/AppShell';
import { ErrorBoundary } from '@/components/ErrorBoundary';
import { ToastContainer } from '@/components/ToastContainer';
import { CommandPalette } from '@/components/CommandPalette';
import { LandingPage } from '@/pages/LandingPage';
import { AuthPage } from '@/pages/AuthPage';
import { DashboardPage } from '@/pages/DashboardPage';
import { WorkspacePage } from '@/pages/WorkspacePage';
import { AgentsPage } from '@/pages/AgentsPage';
import { PlanningPage } from '@/pages/PlanningPage';
import { PreviewPage } from '@/pages/PreviewPage';
import { IntelligencePage } from '@/pages/IntelligencePage';
import { TestingPage } from '@/pages/TestingPage';
import { SecurityPage } from '@/pages/SecurityPage';
import { DocsPage } from '@/pages/DocsPage';
import { MemoryPage } from '@/pages/MemoryPage';
import { GitPage } from '@/pages/GitPage';
import { DeploymentsPage } from '@/pages/DeploymentsPage';
import { ObservabilityPage } from '@/pages/ObservabilityPage';
import { SettingsPage } from '@/pages/SettingsPage';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

export function App() {
  return (
    <MotionConfig reducedMotion="user">
      <ErrorBoundary>
        <QueryClientProvider client={queryClient}>
          <BrowserRouter>
            <CommandPalette />
            <ToastContainer />
            <Routes>
              <Route path="/" element={<LandingPage />} />
              <Route path="/auth" element={<AuthPage />} />
              <Route path="/preview/:projectId" element={<PreviewPage />} />
              <Route element={<AppShell />}>
                <Route path="/dashboard" element={<DashboardPage />} />
                <Route path="/workspace" element={<WorkspacePage />} />
                <Route path="/workspace/:projectId" element={<WorkspacePage />} />
                <Route path="/agents" element={<AgentsPage />} />
                <Route path="/planning" element={<PlanningPage />} />
                <Route path="/intelligence" element={<IntelligencePage />} />
                <Route path="/testing" element={<TestingPage />} />
                <Route path="/security" element={<SecurityPage />} />
                <Route path="/docs" element={<DocsPage />} />
                <Route path="/memory" element={<MemoryPage />} />
                <Route path="/git" element={<GitPage />} />
                <Route path="/deployments" element={<DeploymentsPage />} />
                <Route path="/observability" element={<ObservabilityPage />} />
                <Route path="/settings" element={<SettingsPage />} />
              </Route>
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </BrowserRouter>
        </QueryClientProvider>
      </ErrorBoundary>
    </MotionConfig>
  );
}

export default App;
