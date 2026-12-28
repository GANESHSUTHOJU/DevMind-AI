import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import type { Project, ToastMessage, User } from '@/types/api';

function applyThemeClass(theme: 'dark' | 'light') {
  if (typeof document === 'undefined') return;
  document.documentElement.classList.toggle('light', theme === 'light');
  document.documentElement.classList.toggle('dark', theme === 'dark');
}

interface AppState {
  user: User | null;
  token: string | null;
  activeProjectId: string | null;
  projects: Project[];
  executionMode: 'fast' | 'balanced' | 'deep' | 'local' | 'custom';
  theme: 'dark' | 'light';
  sidebarCollapsed: boolean;
  commandPaletteOpen: boolean;
  toasts: ToastMessage[];
  setAuth: (user: User | null, token: string | null) => void;
  logout: () => void;
  setActiveProjectId: (id: string | null) => void;
  setProjects: (projects: Project[]) => void;
  setExecutionMode: (mode: 'fast' | 'balanced' | 'deep' | 'local' | 'custom') => void;
  setTheme: (theme: 'dark' | 'light') => void;
  toggleTheme: () => void;
  toggleSidebar: () => void;
  setCommandPaletteOpen: (open: boolean) => void;
  addToast: (toast: Omit<ToastMessage, 'id'>) => void;
  removeToast: (id: string) => void;
}

export const useAppStore = create<AppState>()(
  persist(
    (set) => ({
      user: null,
      token: localStorage.getItem('devmind_token'),
      activeProjectId: null,
      projects: [],
      executionMode: 'balanced',
      theme: 'light',
      sidebarCollapsed: false,
      commandPaletteOpen: false,
      toasts: [],
      setAuth: (user, token) => {
        if (token) {
          localStorage.setItem('devmind_token', token);
        } else {
          localStorage.removeItem('devmind_token');
        }
        set({ user, token });
      },
      logout: () => {
        localStorage.removeItem('devmind_token');
        set({ user: null, token: null, activeProjectId: null, projects: [] });
      },
      setActiveProjectId: (id) => set({ activeProjectId: id }),
      setProjects: (projects) => set({ projects }),
      setExecutionMode: (executionMode) => set({ executionMode }),
      setTheme: (theme) => {
        applyThemeClass(theme);
        set({ theme });
      },
      toggleTheme: () =>
        set((s) => {
          const next = s.theme === 'dark' ? 'light' : 'dark';
          applyThemeClass(next);
          return { theme: next };
        }),
      toggleSidebar: () => set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),
      setCommandPaletteOpen: (commandPaletteOpen) => set({ commandPaletteOpen }),
      addToast: (toast) => {
        const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
        const safeDesc =
          toast.description === undefined || toast.description === null
            ? undefined
            : typeof toast.description === 'string'
              ? toast.description
              : JSON.stringify(toast.description);
        set((s) => ({ toasts: [...s.toasts, { ...toast, description: safeDesc, id }] }));
        setTimeout(() => {
          set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) }));
        }, 4500);
      },
      removeToast: (id) => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })),
    }),
    {
      name: 'devmind-layout-prefs-v2',
      partialize: (state) => ({
        activeProjectId: state.activeProjectId,
        executionMode: state.executionMode,
        theme: state.theme,
        sidebarCollapsed: state.sidebarCollapsed,
      }),
      onRehydrateStorage: () => (state) => {
        applyThemeClass(state?.theme || 'light');
      },
    },
  ),
);
