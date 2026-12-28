import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import {
  LayoutDashboard,
  Code2,
  Bot,
  ListChecks,
  Network,
  TestTube2,
  ShieldCheck,
  BookOpen,
  Brain,
  GitBranch,
  Rocket,
  Activity,
  Settings,
  Search,
  FolderKanban,
  Moon,
  Sun,
} from 'lucide-react';
import { useAppStore } from '@/store/useAppStore';

const COMMANDS = [
  { label: 'Engineering Dashboard', path: '/dashboard', icon: LayoutDashboard, shortcut: 'G D' },
  { label: 'AI Development Workspace', path: '/workspace', icon: Code2, shortcut: 'G W' },
  { label: 'Agent Command Center', path: '/agents', icon: Bot, shortcut: 'G A' },
  { label: 'Intelligent Project Planning', path: '/planning', icon: ListChecks, shortcut: 'G P' },
  { label: 'Repository Intelligence', path: '/intelligence', icon: Network, shortcut: 'G I' },
  { label: 'Testing & Self-Healing Center', path: '/testing', icon: TestTube2, shortcut: 'G T' },
  { label: 'Security & Code Review', path: '/security', icon: ShieldCheck, shortcut: 'G S' },
  { label: 'Documentation Studio', path: '/docs', icon: BookOpen, shortcut: 'G O' },
  { label: 'Memory & Knowledge Center', path: '/memory', icon: Brain, shortcut: 'G M' },
  { label: 'Git & Version Control', path: '/git', icon: GitBranch, shortcut: 'G G' },
  { label: 'Deployment Center', path: '/deployments', icon: Rocket, shortcut: 'G R' },
  { label: 'AI Observability Center', path: '/observability', icon: Activity, shortcut: 'G B' },
  { label: 'Settings & AI Providers', path: '/settings', icon: Settings, shortcut: 'G ,' },
];

export function CommandPalette() {
  const open = useAppStore((s) => s.commandPaletteOpen);
  const setOpen = useAppStore((s) => s.setCommandPaletteOpen);
  const projects = useAppStore((s) => s.projects);
  const setActiveProjectId = useAppStore((s) => s.setActiveProjectId);
  const theme = useAppStore((s) => s.theme);
  const toggleTheme = useAppStore((s) => s.toggleTheme);

  const [query, setQuery] = useState('');
  const [selectedIdx, setSelectedIdx] = useState(0);
  const navigate = useNavigate();

  const entries = useMemo(() => {
    const q = query.trim().toLowerCase();
    const navEntries = COMMANDS.filter((c) => c.label.toLowerCase().includes(q)).map((c) => ({
      id: `nav:${c.path}`,
      label: c.label,
      meta: c.shortcut,
      category: 'Pages',
      icon: c.icon,
      run: () => navigate(c.path),
    }));
    const projEntries = projects
      .filter((p) => p.name.toLowerCase().includes(q))
      .slice(0, 6)
      .map((p) => ({
        id: `proj:${p.id}`,
        label: `Switch Project: ${p.name}`,
        meta: p.status,
        category: 'Projects',
        icon: FolderKanban,
        run: () => {
          setActiveProjectId(p.id);
          navigate(`/workspace/${p.id}`);
        },
      }));
    const themeLabel = theme === 'dark' ? 'Switch to Light Theme' : 'Switch to Dark Theme';
    const actionEntries = themeLabel.toLowerCase().includes(q)
      ? [
          {
            id: 'action:theme',
            label: themeLabel,
            meta: 'Theme',
            category: 'Actions',
            icon: theme === 'dark' ? Sun : Moon,
            run: () => toggleTheme(),
          },
        ]
      : [];
    return [...projEntries, ...navEntries, ...actionEntries];
  }, [query, projects, theme, navigate, setActiveProjectId, toggleTheme]);

  useEffect(() => {
    setSelectedIdx(0);
  }, [query, open]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setOpen(!open);
      } else if (e.key === 'Escape' && open) {
        setOpen(false);
      } else if (open && e.key === 'ArrowDown') {
        e.preventDefault();
        setSelectedIdx((i) => (entries.length ? (i + 1) % entries.length : 0));
      } else if (open && e.key === 'ArrowUp') {
        e.preventDefault();
        setSelectedIdx((i) => (entries.length ? (i - 1 + entries.length) % entries.length : 0));
      } else if (open && e.key === 'Enter' && entries[selectedIdx]) {
        e.preventDefault();
        entries[selectedIdx].run();
        setOpen(false);
        setQuery('');
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, setOpen, entries, selectedIdx]);

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.15 }}
          className="fixed inset-0 z-50 flex items-start justify-center bg-black/50 backdrop-blur-xs pt-20 px-4"
          onClick={() => setOpen(false)}
        >
          <motion.div
            initial={{ opacity: 0, y: -10, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -8, scale: 0.98 }}
            transition={{ duration: 0.16, ease: 'easeOut' }}
            className="w-full max-w-xl rounded-2xl border border-white/10 bg-[#151A24] shadow-2xl overflow-hidden"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center gap-3 border-b border-white/10 px-4 py-3.5">
              <Search className="h-4 w-4 text-[#8B5CF6]" />
              <input
                autoFocus
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Jump to page or engineering center..."
                className="w-full bg-transparent text-sm text-[#F8FAFC] placeholder-[#94A3B8] focus:outline-none border-none shadow-none"
              />
              <kbd className="rounded bg-[#191F2B] px-1.5 py-0.5 text-[10px] font-mono text-[#94A3B8]">ESC</kbd>
            </div>
            <div className="max-h-80 overflow-y-auto p-2 space-y-0.5">
              {entries.map((entry, idx) => {
                const Icon = entry.icon;
                const active = idx === selectedIdx;
                return (
                  <button
                    key={entry.id}
                    onMouseEnter={() => setSelectedIdx(idx)}
                    onClick={() => {
                      entry.run();
                      setOpen(false);
                      setQuery('');
                    }}
                    className={`flex w-full items-center justify-between rounded-xl px-3 py-2.5 text-left text-xs transition-colors ${
                      active
                        ? 'bg-[#8B5CF6]/15 text-[#F8FAFC] border border-[#8B5CF6]/30'
                        : 'text-[#F8FAFC] hover:bg-[#191F2B] border border-transparent'
                    }`}
                  >
                    <span className="flex items-center gap-3 min-w-0">
                      <Icon className="h-4 w-4 text-[#8B5CF6] shrink-0" />
                      <span className="truncate font-medium">{entry.label}</span>
                    </span>
                    <span className="flex items-center gap-2 shrink-0">
                      <span className="text-[10px] text-[#94A3B8] uppercase">{entry.category}</span>
                      <span className="rounded bg-[#191F2B] px-1.5 py-0.5 font-mono text-[10px] text-[#94A3B8]">
                        {entry.meta}
                      </span>
                    </span>
                  </button>
                );
              })}
              {entries.length === 0 && (
                <div className="py-8 text-center text-xs text-[#94A3B8]">No matching commands or projects</div>
              )}
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
