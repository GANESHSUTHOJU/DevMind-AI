import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Activity,
  Bot,
  CheckCircle2,
  Code2,
  Coins,
  FolderGit2,
  FolderKanban,
  FolderPlus,
  Search,
  Settings,
  Sparkles,
  Terminal,
  Upload,
  Zap,
} from 'lucide-react';
import { api, formatApiError } from '@/services/api';
import { useAppStore } from '@/store/useAppStore';
import { LivePulseDot, StaggerGrid, StaggerItem } from '@/components/MotionPrimitives';
import type { DashboardStats, Project } from '@/types/api';

const STARTER_CARDS = [
  { id: '', label: 'Blank / AI Prompt', desc: 'Start empty and build via agents', icon: Sparkles },
  { id: 'python-api', label: 'Python FastAPI', desc: 'REST API + health + pytest', icon: Zap },
  { id: 'python-cli', label: 'Python CLI', desc: 'Modular Python + unit tests', icon: Terminal },
  { id: 'react-web', label: 'React + Vite', desc: 'Typed frontend starter', icon: Code2 },
];

export function DashboardPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { user, projects, setProjects, setActiveProjectId, addToast } = useAppStore();

  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [templateId, setTemplateId] = useState('');
  const [githubRepo, setGithubRepo] = useState('');
  const [autonomyMode, setAutonomyMode] = useState<'assist' | 'collaborative' | 'autonomous'>('collaborative');
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState('');

  const { data: stats, isLoading: loadingStats } = useQuery<DashboardStats>({
    queryKey: ['dashboard-stats'],
    queryFn: async () => (await api.get('/projects/dashboard')).data,
  });

  const { data: projectList = [], isLoading: loadingProjects } = useQuery<Project[]>({
    queryKey: ['projects', searchQuery, statusFilter],
    queryFn: async () => {
      const res = await api.get('/projects', {
        params: { q: searchQuery || undefined, status: statusFilter || undefined },
      });
      setProjects(res.data);
      return res.data;
    },
  });

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreateError('');
    const trimmed = name.trim();
    if (!trimmed) {
      setCreateError('Please enter a project title.');
      return;
    }
    setCreating(true);
    try {
      const res = await api.post('/projects', {
        name: trimmed,
        description: description.trim(),
        source_type: githubRepo.trim() ? 'github_import' : templateId ? 'template' : 'natural_language',
        template_id: templateId || undefined,
        github_repo: githubRepo.trim() || undefined,
        autonomy_mode: autonomyMode,
      });
      setProjects([res.data, ...projects.filter((p) => p.id !== res.data.id)]);
      setActiveProjectId(res.data.id);
      setName('');
      setDescription('');
      setTemplateId('');
      setGithubRepo('');
      await queryClient.invalidateQueries({ queryKey: ['projects'] });
      await queryClient.invalidateQueries({ queryKey: ['dashboard-stats'] });
      addToast({ type: 'success', title: 'Project created', description: res.data.name });
      navigate(`/workspace/${res.data.id}`);
    } catch (err) {
      const msg = formatApiError(err, 'Project creation failed');
      setCreateError(msg);
      addToast({ type: 'error', title: 'Create failed', description: msg });
    } finally {
      setCreating(false);
    }
  };

  const handleZipUpload = async (projectId: string, file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    try {
      const res = await api.post(`/projects/${projectId}/import-zip`, fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      addToast({
        type: 'success',
        title: 'ZIP Imported',
        description: `Imported ${res.data.imported_count} files safely.`,
      });
      await queryClient.invalidateQueries({ queryKey: ['projects'] });
    } catch (err) {
      addToast({ type: 'error', title: 'ZIP import rejected', description: formatApiError(err) });
    }
  };

  const kpis = stats
    ? [
        { label: 'Total Projects', value: stats.total_projects, icon: FolderKanban, color: '#8B5CF6' },
        { label: 'Active Projects', value: stats.active_projects, icon: Zap, color: '#06B6D4' },
        { label: 'Completed', value: stats.completed_projects, icon: CheckCircle2, color: '#22C55E' },
        { label: 'Running Workflows', value: stats.running_workflows, icon: Activity, color: '#8B5CF6', pulse: stats.running_workflows > 0 },
        { label: 'Active Agents', value: stats.active_agents, icon: Bot, color: '#06B6D4', pulse: stats.active_agents > 0 },
        { label: 'Failed Tasks', value: stats.failed_tasks, icon: Terminal, color: '#EF4444' },
        { label: 'Test Success Rate', value: `${stats.test_success_rate}%`, icon: CheckCircle2, color: '#22C55E' },
        { label: 'Tokens Used', value: stats.total_tokens.toLocaleString(), icon: Sparkles, color: '#8B5CF6' },
        { label: 'Est. AI Cost', value: `$${stats.estimated_cost_usd.toFixed(4)}`, icon: Coins, color: '#F59E0B' },
      ]
    : [];

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Header Banner */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-white/10 bg-[#151A24] p-5">
        <div>
          <div className="text-xs font-mono uppercase tracking-wider text-[#06B6D4]">
            Engineering Command Center
          </div>
          <h1 className="mt-1 text-2xl font-bold text-[#F8FAFC]">
            Welcome back{user?.username ? `, ${user.username}` : ''}
          </h1>
          <p className="text-sm text-[#94A3B8]">
            Manage autonomous workspaces, inspect real backend telemetry, or launch a new project.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <button
            onClick={() => navigate('/settings')}
            className="inline-flex items-center gap-2 rounded-xl border border-white/10 bg-[#0E1118] px-3.5 py-2 text-xs font-medium text-[#F8FAFC] hover:border-[#8B5CF6]/50 transition"
          >
            <Settings className="h-3.5 w-3.5 text-[#8B5CF6]" /> AI Provider Vault
          </button>
          <button
            onClick={() => navigate('/workspace')}
            className="inline-flex items-center gap-2 rounded-xl bg-[#8B5CF6] px-4 py-2 text-xs font-semibold text-white hover:bg-[#7C3AED] shadow-md shadow-[#8B5CF6]/20 transition"
          >
            <Code2 className="h-3.5 w-3.5" /> Open IDE Workspace
          </button>
        </div>
      </div>

      {/* Real KPI Metrics */}
      {loadingStats ? (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
          {Array.from({ length: 5 }).map((_, i) => (
            <div key={i} className="h-22 rounded-xl bg-[#151A24] animate-pulse border border-white/5" />
          ))}
        </div>
      ) : (
        <StaggerGrid className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
          {kpis.map((k) => {
            const Icon = k.icon;
            return (
              <StaggerItem
                key={k.label}
                className="rounded-xl border border-white/10 bg-[#151A24] p-4 card-elevated"
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs text-[#94A3B8]">{k.label}</span>
                  <div className="flex items-center gap-1.5">
                    {k.pulse && <LivePulseDot color="#22C55E" />}
                    <Icon style={{ color: k.color }} className="h-4 w-4 opacity-85" />
                  </div>
                </div>
                <div className="mt-2 text-xl font-bold font-mono tabular-nums text-[#F8FAFC]">
                  {k.value}
                </div>
              </StaggerItem>
            );
          })}
        </StaggerGrid>
      )}

      {/* Create Project Studio + Recent Activity */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <form
          onSubmit={handleCreate}
          className="lg:col-span-7 rounded-2xl border border-white/10 bg-[#151A24] p-6 space-y-4"
        >
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-base font-semibold">
              <Sparkles className="h-4 w-4 text-[#8B5CF6]" />
              Create Software Project
            </div>
            <span className="text-[11px] font-mono text-[#94A3B8]">Step 1 · Initialize Workspace</span>
          </div>

          {createError && (
            <div className="rounded-xl border border-[#EF4444]/40 bg-[#EF4444]/10 px-3 py-2 text-xs text-[#FCA5A5]">
              {createError}
            </div>
          )}

          {/* Visual Starter Cards */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
            {STARTER_CARDS.map((card) => {
              const Icon = card.icon;
              const selected = templateId === card.id;
              return (
                <button
                  type="button"
                  key={card.label}
                  onClick={() => setTemplateId(card.id)}
                  className={`rounded-xl border p-2.5 text-left transition-all ${
                    selected
                      ? 'border-[#8B5CF6] bg-[#8B5CF6]/10 shadow-sm'
                      : 'border-white/10 bg-[#0E1118] hover:border-[#8B5CF6]/40'
                  }`}
                >
                  <Icon className={`h-4 w-4 ${selected ? 'text-[#8B5CF6]' : 'text-[#94A3B8]'}`} />
                  <div className="mt-1.5 text-xs font-semibold text-[#F8FAFC]">{card.label}</div>
                  <div className="text-[10px] text-[#94A3B8] line-clamp-1">{card.desc}</div>
                </button>
              );
            })}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <input
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Project Title (e.g., Billing API)"
              className="rounded-xl border border-white/10 bg-[#0E1118] px-3.5 py-2 text-sm text-[#F8FAFC]"
            />
            <select
              aria-label="Template selector"
              value={templateId}
              onChange={(e) => setTemplateId(e.target.value)}
              className="rounded-xl border border-white/10 bg-[#0E1118] px-3.5 py-2 text-sm text-[#F8FAFC]"
            >
              <option value="">Blank / Natural Language</option>
              <option value="python-api">Template: Python FastAPI Service</option>
              <option value="python-cli">Template: Python CLI + Pytest</option>
              <option value="react-web">Template: React + Vite Web App</option>
            </select>
          </div>

          <textarea
            rows={3}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Describe what you want DevMind AI to build or maintain..."
            className="w-full rounded-xl border border-white/10 bg-[#0E1118] px-3.5 py-2.5 text-sm text-[#F8FAFC]"
          />

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <input
              value={githubRepo}
              onChange={(e) => setGithubRepo(e.target.value)}
              placeholder="Optional GitHub repo (owner/repo)"
              className="rounded-xl border border-white/10 bg-[#0E1118] px-3.5 py-2 text-sm text-[#F8FAFC]"
            />
            <select
              value={autonomyMode}
              onChange={(e) =>
                setAutonomyMode(e.target.value as 'assist' | 'collaborative' | 'autonomous')
              }
              className="rounded-xl border border-white/10 bg-[#0E1118] px-3.5 py-2 text-sm text-[#F8FAFC]"
            >
              <option value="assist">Autonomy: Assist Mode</option>
              <option value="collaborative">Autonomy: Collaborative Mode</option>
              <option value="autonomous">Autonomy: Autonomous Mode</option>
            </select>
          </div>

          <button
            type="submit"
            disabled={creating}
            className="inline-flex items-center gap-2 rounded-xl bg-[#8B5CF6] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[#7C3AED] shadow-md shadow-[#8B5CF6]/20 disabled:opacity-50 transition"
          >
            <FolderPlus className="h-4 w-4" />
            {creating ? 'Creating...' : 'Create & Open Workspace'}
          </button>
        </form>

        <div className="lg:col-span-5 rounded-2xl border border-white/10 bg-[#151A24] p-6 flex flex-col">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2 text-base font-semibold">
              <Activity className="h-4 w-4 text-[#06B6D4]" />
              Recent Activity
            </div>
            <span className="text-[11px] font-mono text-[#94A3B8]">Audit Feed</span>
          </div>
          <div className="space-y-2 flex-1 max-h-72 overflow-y-auto">
            {stats?.recent_activity?.length ? (
              stats.recent_activity.map((act) => (
                <div
                  key={act.id}
                  className="flex items-center justify-between rounded-xl border border-white/5 bg-[#0E1118] px-3.5 py-2.5 text-xs"
                >
                  <span className="font-mono text-[#F8FAFC] flex items-center gap-2">
                    <span className="h-1.5 w-1.5 rounded-full bg-[#06B6D4]" />
                    {act.action}
                  </span>
                  <span className="text-[#94A3B8] font-mono text-[11px]">
                    {new Date(act.created_at).toLocaleTimeString()}
                  </span>
                </div>
              ))
            ) : (
              <div className="text-xs text-[#94A3B8] py-12 text-center">No recent activity logged yet.</div>
            )}
          </div>
        </div>
      </div>

      {/* Project List */}
      <div className="rounded-2xl border border-white/10 bg-[#151A24] p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-base font-semibold flex items-center gap-2">
            <FolderGit2 className="h-4 w-4 text-[#8B5CF6]" /> Your Projects ({projectList.length})
          </h2>
          <div className="flex items-center gap-2">
            <div className="relative">
              <Search className="h-3.5 w-3.5 text-[#94A3B8] absolute left-2.5 top-2.5" />
              <input
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Filter projects..."
                className="rounded-xl border border-white/10 bg-[#0E1118] pl-8 pr-3 py-1.5 text-xs text-[#F8FAFC]"
              />
            </div>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-xl border border-white/10 bg-[#0E1118] px-3 py-1.5 text-xs text-[#F8FAFC]"
            >
              <option value="">All Statuses</option>
              <option value="active">Active</option>
              <option value="completed">Completed</option>
              <option value="archived">Archived</option>
            </select>
          </div>
        </div>

        {loadingProjects ? (
          <div className="h-24 animate-pulse rounded-xl bg-[#0E1118]" />
        ) : projectList.length === 0 ? (
          <div className="py-10 text-center text-sm text-[#94A3B8]">
            No projects yet. Create your first project above to start building.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {projectList.map((proj) => (
              <div
                key={proj.id}
                className="rounded-xl border border-white/10 bg-[#0E1118] p-4 flex flex-col justify-between gap-3 card-elevated"
              >
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="font-semibold text-sm text-[#F8FAFC] truncate">{proj.name}</h3>
                    <span className="rounded-full bg-[#8B5CF6]/15 px-2.5 py-0.5 font-mono text-[10px] text-[#C4B5FD]">
                      {proj.autonomy_mode}
                    </span>
                  </div>
                  <p className="mt-1.5 text-xs text-[#94A3B8] line-clamp-2">
                    {proj.description || 'No description provided.'}
                  </p>
                </div>
                <div className="flex items-center justify-between border-t border-white/10 pt-3 text-xs">
                  <span className="font-mono text-[#94A3B8]">{proj.file_count} files</span>
                  <div className="flex items-center gap-2">
                    <label className="cursor-pointer inline-flex items-center gap-1 rounded-lg border border-white/10 px-2.5 py-1 text-[11px] text-[#94A3B8] hover:text-[#F8FAFC]">
                      <Upload className="h-3 w-3" /> ZIP
                      <input
                        type="file"
                        accept=".zip"
                        className="hidden"
                        onChange={(e) => {
                          const file = e.target.files?.[0];
                          if (file) void handleZipUpload(proj.id, file);
                        }}
                      />
                    </label>
                    <button
                      onClick={() => {
                        setActiveProjectId(proj.id);
                        navigate(`/workspace/${proj.id}`);
                      }}
                      className="rounded-lg bg-[#8B5CF6] px-3 py-1 text-[11px] font-semibold text-white hover:bg-[#7C3AED] transition"
                    >
                      Open IDE →
                    </button>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
