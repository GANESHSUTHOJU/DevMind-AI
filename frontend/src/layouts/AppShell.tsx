import { useEffect, useState } from 'react';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  Activity,
  BookOpen,
  Bot,
  Brain,
  ChevronLeft,
  ChevronRight,
  Code2,
  Cpu,
  GitBranch,
  LayoutDashboard,
  ListChecks,
  LogOut,
  Moon,
  Network,
  Rocket,
  Search,
  Settings,
  ShieldCheck,
  Sun,
  TestTube2,
} from 'lucide-react';
import { api } from '@/services/api';
import { useAppStore } from '@/store/useAppStore';
import { LivePulseDot, PageTransition } from '@/components/MotionPrimitives';

const NAV_GROUPS = [
  {
    group: 'Build',
    items: [
      { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
      { to: '/workspace', label: 'IDE Workspace', icon: Code2 },
      { to: '/planning', label: 'Planning', icon: ListChecks },
    ],
  },
  {
    group: 'Intelligence',
    items: [
      { to: '/agents', label: 'Agent Center', icon: Bot },
      { to: '/intelligence', label: 'Repo Intel', icon: Network },
      { to: '/memory', label: 'Memory & RAG', icon: Brain },
    ],
  },
  {
    group: 'Quality & Ops',
    items: [
      { to: '/testing', label: 'Test & Heal', icon: TestTube2 },
      { to: '/security', label: 'Security', icon: ShieldCheck },
      { to: '/docs', label: 'Docs Studio', icon: BookOpen },
      { to: '/git', label: 'Git Control', icon: GitBranch },
      { to: '/deployments', label: 'Deployments', icon: Rocket },
      { to: '/observability', label: 'Observability', icon: Activity },
    ],
  },
  {
    group: 'System',
    items: [{ to: '/settings', label: 'Settings', icon: Settings }],
  },
];

export function AppShell() {
  const navigate = useNavigate();
  const location = useLocation();
  const {
    user,
    token,
    projects,
    activeProjectId,
    setProjects,
    setActiveProjectId,
    setAuth,
    logout,
    sidebarCollapsed,
    toggleSidebar,
    theme,
    toggleTheme,
    setCommandPaletteOpen,
    executionMode,
    setExecutionMode,
  } = useAppStore();
  const [loadingProjects, setLoadingProjects] = useState(false);

  useEffect(() => {
    if (!token) {
      navigate('/auth');
      return;
    }
    if (!user) {
      api
        .get('/auth/me')
        .then((r) => setAuth(r.data, token))
        .catch(() => {
          logout();
          navigate('/auth');
        });
    }
    setLoadingProjects(true);
    api
      .get('/projects')
      .then((r) => {
        setProjects(r.data);
        if (r.data.length > 0 && (!activeProjectId || !r.data.some((p: { id: string }) => p.id === activeProjectId))) {
          setActiveProjectId(r.data[0].id);
        }
      })
      .catch(() => {
        // handled by interceptor
      })
      .finally(() => setLoadingProjects(false));
  }, [token]);

  const handleLogout = async () => {
    try {
      await api.post('/auth/logout');
    } catch {
      // ignore
    }
    logout();
    navigate('/auth');
  };

  const initials = (user?.username || 'DM').slice(0, 2).toUpperCase();

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-[var(--bg-main)] text-[var(--text-primary)] devmind-ambient">
      {/* Grouped Animated Sidebar */}
      <motion.aside
        animate={{ width: sidebarCollapsed ? 68 : 238 }}
        transition={{ duration: 0.2, ease: 'easeInOut' }}
        className="flex flex-col shrink-0 border-r border-[var(--border-subtle)] bg-[var(--bg-sidebar)] backdrop-blur-md z-20"
      >
        <div className="flex h-14 items-center justify-between border-b border-[var(--border-subtle)] px-3">
          {!sidebarCollapsed && (
            <button
              onClick={() => navigate('/')}
              className="flex items-center gap-2.5 text-left group"
            >
              <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-gradient-to-br from-[#8B5CF6] to-[#06B6D4] text-white shadow-sm group-hover:scale-105 transition-transform">
                <Cpu className="h-4 w-4" />
              </div>
              <div>
                <div className="text-sm font-bold tracking-tight">DevMind AI</div>
                <div className="text-[10px] text-[#06B6D4] font-mono flex items-center gap-1.5">
                  <LivePulseDot color="#06B6D4" /> OS v2.0
                </div>
              </div>
            </button>
          )}
          <button
            onClick={toggleSidebar}
            aria-label="Toggle sidebar"
            className="rounded-lg p-1.5 text-[#94A3B8] hover:bg-white/5 hover:text-[#F8FAFC] transition-colors"
          >
            {sidebarCollapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto p-2.5 space-y-4" aria-label="Primary navigation">
          {NAV_GROUPS.map((section) => (
            <div key={section.group} className="space-y-0.5">
              {!sidebarCollapsed && (
                <div className="px-2.5 pb-1 text-[10px] font-semibold uppercase tracking-wider text-[#94A3B8]/80">
                  {section.group}
                </div>
              )}
              {section.items.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    title={item.label}
                    className={({ isActive }) =>
                      `relative flex items-center gap-3 rounded-lg px-2.5 py-2 text-xs font-medium transition-colors ${
                        isActive
                          ? 'text-[#F8FAFC]'
                          : 'text-[#94A3B8] hover:bg-white/5 hover:text-[#F8FAFC]'
                      }`
                    }
                  >
                    {({ isActive }) => (
                      <>
                        {isActive && (
                          <motion.span
                            layoutId="activeNavPill"
                            transition={{ type: 'spring', stiffness: 380, damping: 32 }}
                            className="absolute inset-0 rounded-lg bg-[#8B5CF6]/15 border border-[#8B5CF6]/35"
                          />
                        )}
                        <Icon
                          className={`relative z-10 h-4 w-4 shrink-0 transition-transform ${
                            isActive ? 'text-[#8B5CF6] scale-105' : 'text-[#8B5CF6]/75'
                          }`}
                        />
                        {!sidebarCollapsed && <span className="relative z-10 truncate">{item.label}</span>}
                      </>
                    )}
                  </NavLink>
                );
              })}
            </div>
          ))}
        </nav>

        <div className="border-t border-[var(--border-subtle)] p-2.5 space-y-1">
          <button
            onClick={toggleTheme}
            className="flex w-full items-center gap-3 rounded-lg px-2.5 py-2 text-xs text-[#94A3B8] hover:bg-white/5 hover:text-[#F8FAFC] transition-colors"
          >
            {theme === 'dark' ? <Sun className="h-4 w-4 text-[#F59E0B]" /> : <Moon className="h-4 w-4 text-[#8B5CF6]" />}
            {!sidebarCollapsed && <span>{theme === 'dark' ? 'Light Theme' : 'Dark Theme'}</span>}
          </button>
          <button
            onClick={handleLogout}
            className="flex w-full items-center gap-3 rounded-lg px-2.5 py-2 text-xs text-[#EF4444] hover:bg-[#EF4444]/10 transition-colors"
          >
            <LogOut className="h-4 w-4" />
            {!sidebarCollapsed && <span>Sign Out</span>}
          </button>
        </div>
      </motion.aside>

      {/* Main Content */}
      <div className="flex flex-1 flex-col min-w-0">
        {/* Global Frosted Topbar */}
        <header className="flex h-14 items-center justify-between border-b border-[var(--border-subtle)] bg-[var(--bg-sidebar)] backdrop-blur-md px-4 gap-2 min-w-0 z-10">
          <div className="flex items-center gap-2 min-w-0 flex-1">
            <select
              aria-label="Active project selector"
              value={activeProjectId || ''}
              onChange={(e) => setActiveProjectId(e.target.value || null)}
              disabled={loadingProjects}
              className="rounded-lg border border-white/10 bg-[#151A24] px-2.5 py-1.5 text-xs font-medium text-[#F8FAFC] focus:border-[#8B5CF6] focus:outline-none max-w-[190px] truncate whitespace-nowrap"
            >
              <option value="">Select Project...</option>
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>

            <select
              aria-label="Execution mode selector"
              value={executionMode}
              onChange={(e) =>
                setExecutionMode(e.target.value as 'fast' | 'balanced' | 'deep' | 'local' | 'custom')
              }
              className="rounded-lg border border-white/10 bg-[#151A24] px-2.5 py-1.5 text-xs text-[#06B6D4] font-mono focus:border-[#8B5CF6] focus:outline-none whitespace-nowrap shrink-0"
            >
              <option value="fast">Mode: Fast</option>
              <option value="balanced">Mode: Balanced</option>
              <option value="deep">Mode: Deep</option>
              <option value="local">Mode: Local</option>
              <option value="custom">Mode: Custom</option>
            </select>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <button
              onClick={toggleTheme}
              aria-label="Toggle light or dark theme"
              title={theme === 'dark' ? 'Switch to Light Theme' : 'Switch to Dark Theme'}
              className="rounded-lg border border-white/10 bg-[#151A24] p-1.5 text-[#94A3B8] hover:text-[#F8FAFC] shrink-0 transition-transform active:scale-95"
            >
              {theme === 'dark' ? <Sun className="h-4 w-4 text-[#F59E0B]" /> : <Moon className="h-4 w-4 text-[#8B5CF6]" />}
            </button>
            <button
              onClick={() => setCommandPaletteOpen(true)}
              className="flex items-center gap-2 rounded-lg border border-white/10 bg-[#151A24] px-2.5 py-1.5 text-xs text-[#94A3B8] hover:text-[#F8FAFC] whitespace-nowrap shrink-0 transition-colors"
            >
              <Search className="h-3.5 w-3.5 shrink-0" />
              <span className="hidden lg:inline">Command Palette</span>
              <kbd className="rounded bg-[#191F2B] px-1 text-[10px]">Ctrl+K</kbd>
            </button>
            {user && (
              <div className="hidden md:flex items-center gap-2 rounded-lg border border-white/10 bg-[#151A24] pl-1.5 pr-2.5 py-1 text-xs whitespace-nowrap shrink-0">
                <span className="flex h-5 w-5 items-center justify-center rounded-md bg-gradient-to-br from-[#8B5CF6] to-[#06B6D4] text-[10px] font-bold text-white">
                  {initials}
                </span>
                <span className="text-[#F8FAFC] font-medium max-w-[100px] truncate">{user.username}</span>
                <LivePulseDot color="#22C55E" />
              </div>
            )}
          </div>
        </header>

        <main className="flex-1 overflow-y-auto p-5">
          <PageTransition key={location.pathname}>
            <Outlet />
          </PageTransition>
        </main>
      </div>
    </div>
  );
}
