import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import Editor, { DiffEditor } from '@monaco-editor/react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { motion } from 'framer-motion';
import {
  AlertTriangle,
  AtSign,
  Bot,
  Check,
  ChevronDown,
  ChevronRight,
  Download,
  ExternalLink,
  FileCode2,
  FilePlus,
  Folder,
  FolderOpen,
  FolderPlus,
  GitCompare,
  Maximize2,
  Minimize2,
  Monitor,
  Play,
  RefreshCw,
  Rocket,
  Save,
  Settings,
  Smartphone,
  Sparkles,
  Square,
  Tablet,
  Terminal as TerminalIcon,
  Trash2,
  Upload,
  X,
  XCircle,
} from 'lucide-react';
import { api, formatApiError } from '@/services/api';
import { useAppStore } from '@/store/useAppStore';
import { useProjectSocket } from '@/hooks/useProjectSocket';
import { SandboxTerminal } from '@/components/SandboxTerminal';
import { WorkspaceShipModal } from '@/components/WorkspaceShipModal';
import type { FileTreeItem, WorkflowItem } from '@/types/api';

const PROVIDER_MODELS: Record<string, string[]> = {
  auto: [],
  gemini: [
    'gemini-3-flash-preview',
    'gemini-3.1-flash-lite',
    'gemini-3.5-flash-lite',
    'gemini-3.1-pro-preview',
    'gemini-flash-latest',
  ],
  groq: ['llama-3.3-70b-versatile', 'qwen/qwen3-32b', 'openai/gpt-oss-120b', 'llama-3.1-8b-instant'],
  openrouter: ['openrouter/free', 'meta-llama/llama-3.3-70b-instruct:free', 'qwen/qwen3-coder:free'],
  openai: ['gpt-4o-mini', 'gpt-4o', 'gpt-4.1-mini', 'gpt-4.1'],
  anthropic: ['claude-sonnet-4-20250514', 'claude-sonnet-4-5', 'claude-haiku-4-5'],
  ollama: ['qwen2.5-coder:7b', 'llama3.2:latest', 'llama3.1:8b'],
};

interface FolderNode {
  name: string;
  fullPath: string;
  folders: Record<string, FolderNode>;
  files: FileTreeItem[];
}

function buildTree(items: FileTreeItem[]): FolderNode {
  const root: FolderNode = { name: '', fullPath: '', folders: {}, files: [] };
  for (const item of items) {
    const parts = item.path.split('/');
    let cur = root;
    for (let i = 0; i < parts.length - 1; i++) {
      const seg = parts[i];
      if (!cur.folders[seg]) {
        cur.folders[seg] = {
          name: seg,
          fullPath: cur.fullPath ? `${cur.fullPath}/${seg}` : seg,
          folders: {},
          files: [],
        };
      }
      cur = cur.folders[seg];
    }
    cur.files.push(item);
  }
  return root;
}

export function WorkspacePage() {
  const { projectId: routeProjectId } = useParams();
  const navigate = useNavigate();
  const { activeProjectId, setActiveProjectId, executionMode, theme, addToast } = useAppStore();
  const projectId = routeProjectId || activeProjectId;

  const [files, setFiles] = useState<FileTreeItem[]>([]);
  const [openTabs, setOpenTabs] = useState<string[]>([]);
  const [activePath, setActivePath] = useState<string | null>(null);
  const [editorContent, setEditorContent] = useState('');
  const [dirtyPaths, setDirtyPaths] = useState<Record<string, boolean>>({});
  const [collapsedFolders, setCollapsedFolders] = useState<Record<string, boolean>>({});
  const [newFilePath, setNewFilePath] = useState('');
  const [searchTerm, setSearchTerm] = useState('');

  const [centerTab, setCenterTab] = useState<'editor' | 'diff' | 'preview'>('editor');
  const [previousContent, setPreviousContent] = useState('');
  const [previewViewport, setPreviewViewport] = useState<'desktop' | 'tablet' | 'mobile'>('desktop');
  const [previewNonce, setPreviewNonce] = useState(0);
  const [previewHtml, setPreviewHtml] = useState('');
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState('');
  const [fullscreenEditor, setFullscreenEditor] = useState(false);
  const [shipModalOpen, setShipModalOpen] = useState(false);
  const [explorerWidthPct, setExplorerWidthPct] = useState<number>(() => {
    const saved = Number(localStorage.getItem('devmind_explorer_pct') || '22');
    return Number.isFinite(saved) && saved >= 14 && saved <= 36 ? saved : 22;
  });
  const [chatWidthPct, setChatWidthPct] = useState<number>(() => {
    const saved = Number(localStorage.getItem('devmind_chat_pct') || '32');
    return Number.isFinite(saved) && saved >= 20 && saved <= 45 ? saved : 32;
  });
  const [contextMenu, setContextMenu] = useState<{ x: number; y: number; path: string } | null>(null);
  const splitContainerRef = useRef<HTMLDivElement | null>(null);

  const [assistantMode, setAssistantMode] = useState<'chat' | 'agent'>('chat');
  const [contextFiles, setContextFiles] = useState<string[]>([]);
  const [providerChoice, setProviderChoice] = useState<string>('auto');
  const [modelChoice, setModelChoice] = useState<string>('');
  const [workflowTypeChoice, setWorkflowTypeChoice] = useState<string>('');
  const [promptInput, setPromptInput] = useState('');
  const [runningWorkflow, setRunningWorkflow] = useState(false);
  const [workflows, setWorkflows] = useState<WorkflowItem[]>([]);
  const [agentExecutions, setAgentExecutions] = useState<Array<Record<string, any>>>([]);
  const [expandedSteps, setExpandedSteps] = useState<Record<string, boolean>>({});
  const [quickProvider, setQuickProvider] = useState<'gemini' | 'groq' | 'openrouter' | 'openai' | 'anthropic'>('gemini');
  const [quickApiKey, setQuickApiKey] = useState('');
  const [savingQuickKey, setSavingQuickKey] = useState(false);
  const [providerStatus, setProviderStatus] = useState<{
    providers: Array<{ provider: string; configured: boolean; is_local: boolean }>;
    ollama_live: boolean;
  } | null>(null);

  const [terminalCmd, setTerminalCmd] = useState('pytest -q');
  const [terminalOutput, setTerminalOutput] = useState('DevMind Isolated Sandbox Console ready.\n');
  const [bottomTab, setBottomTab] = useState<'terminal' | 'events' | 'problems'>('terminal');
  const [liveEvents, setLiveEvents] = useState<Array<Record<string, unknown>>>([]);

  const chatEndRef = useRef<HTMLDivElement | null>(null);
  const activePathRef = useRef<string | null>(null);
  activePathRef.current = activePath;

  useEffect(() => {
    if (routeProjectId && routeProjectId !== activeProjectId) {
      setActiveProjectId(routeProjectId);
    }
  }, [routeProjectId]);

  const openFile = useCallback(
    async (path: string) => {
      if (!projectId) return;
      try {
        const [res, verRes] = await Promise.all([
          api.get(`/files/${projectId}/content`, { params: { path } }),
          api.get(`/files/${projectId}/versions`, { params: { path } }).catch(() => ({ data: [] })),
        ]);
        setActivePath(path);
        setEditorContent(res.data.content);
        const versions = verRes.data || [];
        setPreviousContent(versions.length > 1 ? versions[1].content : '');
        setOpenTabs((tabs) => (tabs.includes(path) ? tabs : [...tabs, path]));
      } catch (err) {
        addToast({ type: 'error', title: 'Failed to open file', description: formatApiError(err) });
      }
    },
    [projectId, addToast],
  );

  const loadFiles = useCallback(
    async (autoOpenFirst = true) => {
      if (!projectId) return;
      try {
        const res = await api.get<FileTreeItem[]>(`/files/${projectId}`);
        setFiles(res.data);
        if (autoOpenFirst && res.data.length > 0) {
          const current = activePathRef.current;
          if (!current || !res.data.some((f) => f.path === current)) {
            await openFile(res.data[0].path);
          }
        }
      } catch (err) {
        addToast({ type: 'error', title: 'Failed to load files', description: formatApiError(err) });
      }
    },
    [projectId, openFile, addToast],
  );

  const loadWorkflowsAndAgents = useCallback(async () => {
    if (!projectId) return;
    try {
      const [wfRes, agRes] = await Promise.all([
        api.get(`/workflows/${projectId}`),
        api.get(`/agents/executions/${projectId}`),
      ]);
      setWorkflows(wfRes.data);
      setAgentExecutions(agRes.data.executions || []);
    } catch {
      // ignore initial empty load
    }
  }, [projectId]);

  useEffect(() => {
    setFiles([]);
    setOpenTabs([]);
    setActivePath(null);
    setEditorContent('');
    setDirtyPaths({});
    setContextFiles([]);
    setLiveEvents([]);
    setWorkflows([]);
    setAgentExecutions([]);
    void loadFiles(true);
    void loadWorkflowsAndAgents();
  }, [projectId]);

  const refreshProviderStatus = useCallback(async () => {
    try {
      const res = await api.get('/llm/providers');
      setProviderStatus(res.data);
    } catch {
      // ignore if offline
    }
  }, []);

  useEffect(() => {
    void refreshProviderStatus();
  }, [refreshProviderStatus]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [workflows.length, runningWorkflow]);

  useEffect(() => {
    if (!projectId || centerTab !== 'preview') return;
    let cancelled = false;
    setPreviewLoading(true);
    setPreviewError('');
    api
      .get(`/execution/preview/${projectId}`, { responseType: 'text' })
      .then((res) => {
        if (!cancelled) {
          setPreviewHtml(typeof res.data === 'string' ? res.data : String(res.data || ''));
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setPreviewError(formatApiError(err, 'Failed to render live preview'));
        }
      })
      .finally(() => {
        if (!cancelled) setPreviewLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [projectId, centerTab, previewNonce, files.length]);

  useProjectSocket(
    projectId || null,
    useCallback(
      (ev: Record<string, unknown>) => {
        setLiveEvents((prev) => [ev, ...prev].slice(0, 60));
        if (ev.event_type === 'file.changed') {
          void loadFiles(false);
        }
        if (
          String(ev.event_type).startsWith('workflow.') ||
          String(ev.event_type).startsWith('agent.') ||
          ev.event_type === 'approval.required'
        ) {
          void loadWorkflowsAndAgents();
        }
      },
      [loadFiles, loadWorkflowsAndAgents],
    ),
  );

  const saveFile = useCallback(
    async (pathToSave?: string, contentToSave?: string) => {
      if (!projectId) return;
      const targetPath = pathToSave || activePath;
      if (!targetPath) return;
      try {
        await api.put(`/files/${projectId}`, {
          path: targetPath,
          content: contentToSave ?? editorContent,
          commit_message: `Save ${targetPath} from IDE`,
        });
        setDirtyPaths((d) => ({ ...d, [targetPath]: false }));
        await loadFiles(false);
        setPreviewNonce((n) => n + 1);
        addToast({ type: 'success', title: 'Saved', description: targetPath });
      } catch (err) {
        addToast({ type: 'error', title: 'Save failed', description: formatApiError(err) });
      }
    },
    [projectId, activePath, editorContent, loadFiles, addToast],
  );

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
        e.preventDefault();
        void saveFile();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [saveFile]);

  const createNewFile = async (e: React.FormEvent, asFolder = false) => {
    e.preventDefault();
    if (!projectId || !newFilePath.trim()) return;
    const raw = newFilePath.trim().replace(/^\/+/, '');
    const isFolder = asFolder || raw.endsWith('/');
    const cleanedFolder = raw.replace(/\/+$/, '');
    if (!cleanedFolder) return;
    const created = isFolder ? `${cleanedFolder}/.gitkeep` : raw;
    try {
      await api.put(`/files/${projectId}`, {
        path: created,
        content: isFolder ? '' : '',
        commit_message: isFolder ? `Create folder ${cleanedFolder}` : `Create ${created}`,
      });
      setNewFilePath('');
      await loadFiles(false);
      if (!isFolder) {
        await openFile(created);
        setContextFiles((prev) => (prev.includes(created) ? prev : [...prev, created]));
      } else {
        addToast({ type: 'success', title: 'Folder created', description: cleanedFolder });
      }
    } catch (err) {
      addToast({ type: 'error', title: 'Create failed', description: formatApiError(err) });
    }
  };

  const deleteFile = async (path: string) => {
    if (!projectId || !window.confirm(`Delete ${path}?`)) return;
    try {
      await api.delete(`/files/${projectId}`, { params: { path } });
      setOpenTabs((tabs) => tabs.filter((t) => t !== path));
      setContextFiles((prev) => prev.filter((p) => p !== path));
      if (activePath === path) {
        setActivePath(null);
        setEditorContent('');
      }
      await loadFiles(false);
    } catch (err) {
      addToast({ type: 'error', title: 'Delete failed', description: formatApiError(err) });
    }
  };

  const closeTab = (path: string) => {
    setOpenTabs((tabs) => {
      const remaining = tabs.filter((t) => t !== path);
      if (activePath === path) {
        if (remaining.length > 0) {
          void openFile(remaining[remaining.length - 1]);
        } else {
          setActivePath(null);
          setEditorContent('');
        }
      }
      return remaining;
    });
  };

  const applyStarterTemplate = async (templateId: string) => {
    if (!projectId) return;
    try {
      await api.post(`/projects/${projectId}/apply-template`, null, { params: { template_id: templateId } });
      await loadFiles(true);
      addToast({ type: 'success', title: 'Template applied', description: templateId });
    } catch (err) {
      addToast({ type: 'error', title: 'Template failed', description: formatApiError(err) });
    }
  };

  const handleUploadArtifact = async (file: File) => {
    if (!projectId) return;
    const fd = new FormData();
    fd.append('file', file);
    try {
      if (file.name.toLowerCase().endsWith('.zip')) {
        const res = await api.post(`/projects/${projectId}/import-zip`, fd, {
          headers: { 'Content-Type': 'multipart/form-data' },
        });
        addToast({ type: 'success', title: 'ZIP imported', description: `${res.data.imported_count} files` });
        await loadFiles(true);
      } else {
        const res = await api.post(`/projects/${projectId}/upload`, fd, {
          headers: { 'Content-Type': 'multipart/form-data' },
        });
        await loadFiles(false);
        if (res.data.path) {
          await openFile(res.data.path);
          setContextFiles((prev) => (prev.includes(res.data.path) ? prev : [...prev, res.data.path]));
        }
        addToast({
          type: 'success',
          title: `Added ${res.data.filename}`,
          description: res.data.path ? `Opened ${res.data.path} & attached to chat` : res.data.analysis?.slice(0, 100),
        });
      }
    } catch (err) {
      addToast({ type: 'error', title: 'Upload failed', description: formatApiError(err) });
    }
  };

  const runSandboxCommand = async (overrideCmd?: string) => {
    const cmd = (overrideCmd ?? terminalCmd).trim();
    if (!projectId || !cmd) return;
    setTerminalOutput((prev) => `${prev}\n$ ${cmd}\n[Running in isolated sandbox...]\n`);
    try {
      const res = await api.post('/execution/run', {
        project_id: projectId,
        command: cmd,
        runtime: cmd.startsWith('npm') || cmd.startsWith('node') ? 'node' : 'python',
      });
      setTerminalOutput(
        (prev) =>
          `${prev}[status=${res.data.status}, exit=${res.data.exit_code ?? 'n/a'}]\n${res.data.stdout_log}${res.data.stderr_log}\n`,
      );
    } catch (err) {
      setTerminalOutput((prev) => `${prev}[error] ${formatApiError(err)}\n`);
    }
  };

  const handleToolbarRun = () => {
    const hasUiEntry = files.some(
      (f) => f.path === 'index.html' || f.path.endsWith('.tsx') || f.path.endsWith('.jsx'),
    );
    const hasPythonTests = files.some((f) => f.path.endsWith('.py'));
    if (hasUiEntry && !hasPythonTests && (terminalCmd.trim() === 'pytest -q' || !terminalCmd.trim())) {
      setCenterTab('preview');
      setPreviewNonce((n) => n + 1);
      setTerminalOutput((prev) => `${prev}\n[preview] Rendered interactive Live Preview from workspace UI files.\n`);
      return;
    }
    void runSandboxCommand();
  };

  const handleSendAssistant = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!projectId || !promptInput.trim()) return;
    const text = promptInput.trim();
    const attached = contextFiles.length > 0 ? contextFiles : activePath ? [activePath] : [];

    setRunningWorkflow(true);
    try {
      const endpoint = assistantMode === 'chat' ? '/workflows/chat' : '/workflows/start';
      const payload =
        assistantMode === 'chat'
          ? {
              project_id: projectId,
              message: text,
              context_files: attached,
              execution_mode: providerChoice !== 'auto' ? 'custom' : executionMode,
              provider_override: providerChoice !== 'auto' ? providerChoice : undefined,
              model_override:
                providerChoice !== 'auto' ? modelChoice || PROVIDER_MODELS[providerChoice]?.[0] : undefined,
              apply_edits: true,
            }
          : {
              project_id: projectId,
              user_request: text,
              workflow_type: workflowTypeChoice || undefined,
              execution_mode: providerChoice !== 'auto' ? 'custom' : executionMode,
              provider_override: providerChoice !== 'auto' ? providerChoice : undefined,
              model_override:
                providerChoice !== 'auto' ? modelChoice || PROVIDER_MODELS[providerChoice]?.[0] : undefined,
              context_files: attached,
            };

      const res = await api.post(endpoint, payload);
      setPromptInput('');
      await loadWorkflowsAndAgents();
      await loadFiles(false);

      const filesWritten = (res.data.architecture_json?.files_written as string[] | undefined) || [];
      if (filesWritten.length > 0) {
        const preferred =
          filesWritten.find((p) => p.endsWith('App.tsx') || p.endsWith('.tsx') || p.endsWith('.html')) ||
          filesWritten[0];
        await openFile(preferred);
        if (filesWritten.some((p) => p.endsWith('.tsx') || p.endsWith('.jsx') || p.endsWith('.html'))) {
          setPreviewNonce((n) => n + 1);
          setCenterTab('preview');
        }
      }

      if (res.data.status === 'failed') {
        addToast({
          type: 'error',
          title: 'AI Provider Error',
          description: res.data.error_message || 'See Assistant panel',
        });
      }
    } catch (err) {
      addToast({ type: 'error', title: 'Assistant request failed', description: formatApiError(err) });
    } finally {
      setRunningWorkflow(false);
    }
  };

  const approveWorkflow = async (workflowId: string) => {
    setRunningWorkflow(true);
    try {
      const res = await api.post(`/workflows/${workflowId}/approve`);
      await loadWorkflowsAndAgents();
      await loadFiles(true);
      setPreviewNonce((n) => n + 1);
      addToast({ type: 'success', title: 'Workflow completed', description: `Status: ${res.data.status}` });
    } catch (err) {
      addToast({ type: 'error', title: 'Approval failed', description: formatApiError(err) });
    } finally {
      setRunningWorkflow(false);
    }
  };

  const cancelWorkflow = async (workflowId: string) => {
    try {
      await api.post(`/workflows/${workflowId}/cancel`);
      await loadWorkflowsAndAgents();
      addToast({ type: 'warning', title: 'Workflow cancelled' });
    } catch (err) {
      addToast({ type: 'error', title: 'Cancel failed', description: formatApiError(err) });
    }
  };

  const exportZip = async () => {
    if (!projectId) return;
    try {
      const res = await api.get(`/projects/${projectId}/export`, { responseType: 'blob' });
      const url = window.URL.createObjectURL(res.data);
      const a = document.createElement('a');
      a.href = url;
      a.download = `devmind-${projectId.slice(0, 8)}.zip`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      addToast({ type: 'error', title: 'Export ZIP failed', description: formatApiError(err) });
    }
  };

  const handleSaveQuickKey = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!quickApiKey.trim()) return;
    setSavingQuickKey(true);
    try {
      const keyField = `${quickProvider}_api_key`;
      await api.patch('/settings', {
        [keyField]: quickApiKey.trim(),
        preferred_provider: quickProvider,
      });
      const testRes = await api.post('/llm/test-provider', null, { params: { provider: quickProvider } });
      if (testRes.data.ok) {
        setProviderChoice(quickProvider);
        setModelChoice(PROVIDER_MODELS[quickProvider]?.[0] || '');
        setQuickApiKey('');
        await refreshProviderStatus();
        addToast({ type: 'success', title: `${quickProvider} connected`, description: `${testRes.data.model} (${testRes.data.latency_ms}ms)` });
      } else {
        addToast({ type: 'error', title: `${quickProvider} test failed`, description: testRes.data.detail });
      }
    } catch (err) {
      addToast({ type: 'error', title: 'Failed to save key', description: formatApiError(err) });
    } finally {
      setSavingQuickKey(false);
    }
  };

  const filteredFiles = useMemo(
    () => files.filter((f) => f.path.toLowerCase().includes(searchTerm.toLowerCase())),
    [files, searchTerm],
  );
  const fileTree = useMemo(() => buildTree(filteredFiles), [filteredFiles]);

  const toggleAttachFile = (path: string) => {
    setContextFiles((prev) =>
      prev.includes(path) ? prev.filter((p) => p !== path) : [...prev, path],
    );
  };

  const renderTree = (node: FolderNode, depth = 0) => {
    const folderNames = Object.keys(node.folders).sort();
    const sortedFiles = [...node.files].sort((a, b) => a.path.localeCompare(b.path));
    return (
      <>
        {folderNames.map((fname) => {
          const child = node.folders[fname];
          const isCollapsed = collapsedFolders[child.fullPath];
          return (
            <div key={child.fullPath}>
              <button
                type="button"
                onClick={() =>
                  setCollapsedFolders((c) => ({ ...c, [child.fullPath]: !c[child.fullPath] }))
                }
                style={{ paddingLeft: `${8 + depth * 12}px` }}
                className="flex w-full items-center gap-1.5 rounded px-2 py-1 text-xs text-[#94A3B8] hover:bg-white/5 hover:text-[#F8FAFC]"
              >
                {isCollapsed ? <ChevronRight className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                {isCollapsed ? <Folder className="h-3.5 w-3.5 text-[#8B5CF6]" /> : <FolderOpen className="h-3.5 w-3.5 text-[#8B5CF6]" />}
                <span className="font-mono truncate">{fname}</span>
              </button>
              {!isCollapsed && renderTree(child, depth + 1)}
            </div>
          );
        })}
        {sortedFiles.map((f) => {
          const shortName = f.path.split('/').pop() || f.path;
          const isAttached = contextFiles.includes(f.path);
          return (
            <div
              key={f.id}
              style={{ paddingLeft: `${12 + depth * 12}px` }}
              onClick={() => void openFile(f.path)}
              onContextMenu={(e) => {
                e.preventDefault();
                setContextMenu({ x: e.clientX, y: e.clientY, path: f.path });
              }}
              className={`group flex items-center justify-between rounded px-2 py-1 text-xs cursor-pointer ${
                activePath === f.path
                  ? 'bg-[#8B5CF6]/20 text-[#F8FAFC] font-medium'
                  : 'text-[#94A3B8] hover:bg-white/5 hover:text-[#F8FAFC]'
              }`}
            >
              <span className="flex items-center gap-1.5 font-mono truncate min-w-0">
                <FileCode2 className="h-3.5 w-3.5 shrink-0 text-[#06B6D4]" />
                <span className="truncate">{shortName}</span>
              </span>
              <span className="flex items-center gap-0.5 shrink-0">
                <button
                  type="button"
                  title={isAttached ? 'Remove from chat context' : 'Attach file to chat (@)'}
                  onClick={(e) => {
                    e.stopPropagation();
                    toggleAttachFile(f.path);
                  }}
                  className={`p-0.5 rounded ${
                    isAttached
                      ? 'text-[#8B5CF6] opacity-100'
                      : 'opacity-0 group-hover:opacity-100 text-[#94A3B8] hover:text-[#8B5CF6]'
                  }`}
                >
                  <AtSign className="h-3 w-3" />
                </button>
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    void deleteFile(f.path);
                  }}
                  aria-label={`Delete ${f.path}`}
                  className="opacity-0 group-hover:opacity-100 text-[#EF4444] p-0.5"
                >
                  <Trash2 className="h-3 w-3" />
                </button>
              </span>
            </div>
          );
        })}
      </>
    );
  };

  if (!projectId) {
    return (
      <div className="rounded-xl border border-white/10 bg-[#151A24] p-8 text-center text-sm text-[#94A3B8]">
        Select or create a project in the Dashboard to open the AI Development Workspace.
      </div>
    );
  }

  const startResize = (which: 'left' | 'right') => (e: React.MouseEvent) => {
    e.preventDefault();
    const container = splitContainerRef.current;
    if (!container) return;
    const rect = container.getBoundingClientRect();
    const onMove = (moveEv: MouseEvent) => {
      const relPct = ((moveEv.clientX - rect.left) / rect.width) * 100;
      if (which === 'left') {
        const clamped = Math.max(15, Math.min(35, Math.round(relPct)));
        setExplorerWidthPct(clamped);
        localStorage.setItem('devmind_explorer_pct', String(clamped));
      } else {
        const rightPct = Math.max(20, Math.min(45, Math.round(100 - relPct)));
        setChatWidthPct(rightPct);
        localStorage.setItem('devmind_chat_pct', String(rightPct));
      }
    };
    const onUp = () => {
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
    };
    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
  };

  const currentLang = files.find((f) => f.path === activePath)?.language || 'plaintext';
  const chronologicalWorkflows = [...workflows].reverse();
  const centerWidthPct = fullscreenEditor ? 100 : Math.max(25, 100 - explorerWidthPct - chatWidthPct);

  return (
    <div className="flex flex-col min-h-[600px] md:h-[calc(100vh-5.5rem)] gap-2">
      {/* Top IDE Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-white/10 bg-[#151A24] px-3 py-2">
        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => void saveFile()}
            disabled={!activePath}
            className="inline-flex items-center gap-1.5 rounded bg-[#8B5CF6] px-2.5 py-1 text-xs font-medium text-white disabled:opacity-40"
          >
            <Save className="h-3.5 w-3.5" /> Save
          </button>
          <button
            onClick={handleToolbarRun}
            className="inline-flex items-center gap-1.5 rounded bg-[#22C55E]/20 border border-[#22C55E]/40 px-2.5 py-1 text-xs font-medium text-[#86EFAC]"
          >
            <Play className="h-3.5 w-3.5" /> Run
          </button>
          <a
            href={`/preview/${projectId}`}
            target="_blank"
            rel="noopener noreferrer"
            title="Open Full-Page Live Server in New Tab"
            className="inline-flex items-center gap-1.5 rounded bg-[#06B6D4]/15 border border-[#06B6D4]/35 px-2.5 py-1 text-xs font-medium text-[#06B6D4] hover:bg-[#06B6D4]/25"
          >
            <ExternalLink className="h-3.5 w-3.5" /> Live Server
          </a>
          <button
            onClick={() => setTerminalOutput('Sandbox output cleared.\n')}
            className="inline-flex items-center gap-1.5 rounded bg-white/5 px-2.5 py-1 text-xs text-[#94A3B8] hover:text-[#F8FAFC]"
          >
            <Square className="h-3.5 w-3.5" /> Clear
          </button>
          <button
            onClick={exportZip}
            className="inline-flex items-center gap-1.5 rounded bg-white/5 px-2.5 py-1 text-xs text-[#94A3B8] hover:text-[#F8FAFC]"
          >
            <Download className="h-3.5 w-3.5" /> Export ZIP
          </button>
          <button
            type="button"
            onClick={() => setShipModalOpen(true)}
            className="inline-flex items-center gap-1.5 rounded bg-[#06B6D4]/20 border border-[#06B6D4]/40 px-2.5 py-1 text-xs font-medium text-[#06B6D4] hover:bg-[#06B6D4]/30"
          >
            <Rocket className="h-3.5 w-3.5" /> Git &amp; Deploy
          </button>

          <select
            aria-label="AI Provider selector"
            value={providerChoice}
            onChange={(e) => {
              const p = e.target.value;
              setProviderChoice(p);
              setModelChoice(PROVIDER_MODELS[p]?.[0] || '');
            }}
            className="rounded border border-white/10 bg-[#0E1118] px-2 py-1 text-xs font-mono text-[#F8FAFC]"
          >
            <option value="auto">Provider: Auto Gateway</option>
            <option value="gemini">Provider: Gemini</option>
            <option value="groq">Provider: Groq (Fast/Free)</option>
            <option value="openrouter">Provider: OpenRouter</option>
            <option value="openai">Provider: OpenAI</option>
            <option value="anthropic">Provider: Claude</option>
            <option value="ollama">Provider: Local Ollama</option>
          </select>
          {providerChoice !== 'auto' && (
            <select
              aria-label="AI Model selector"
              value={modelChoice}
              onChange={(e) => setModelChoice(e.target.value)}
              className="rounded border border-white/10 bg-[#0E1118] px-2 py-1 text-xs font-mono text-[#06B6D4]"
            >
              {(PROVIDER_MODELS[providerChoice] || []).map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          )}
        </div>

        <div className="flex items-center gap-2">
          <div className="flex rounded bg-[#0E1118] p-0.5 text-xs">
            <button
              onClick={() => setCenterTab('editor')}
              className={`rounded px-2.5 py-1 ${centerTab === 'editor' ? 'bg-[#8B5CF6] text-white' : 'text-[#94A3B8]'}`}
            >
              Code Editor
            </button>
            <button
              onClick={() => setCenterTab('diff')}
              className={`inline-flex items-center gap-1 rounded px-2.5 py-1 ${centerTab === 'diff' ? 'bg-[#8B5CF6] text-white' : 'text-[#94A3B8]'}`}
            >
              <GitCompare className="h-3 w-3" /> Diff
            </button>
            <button
              onClick={() => setCenterTab('preview')}
              className={`rounded px-2.5 py-1 ${centerTab === 'preview' ? 'bg-[#06B6D4] text-black font-medium' : 'text-[#94A3B8]'}`}
            >
              Live Preview
            </button>
          </div>
          <button
            onClick={() => navigate('/settings')}
            title="AI Provider Settings"
            className="rounded p-1.5 text-[#94A3B8] hover:bg-white/5 hover:text-[#F8FAFC]"
          >
            <Settings className="h-4 w-4" />
          </button>
          <button
            onClick={() => setFullscreenEditor(!fullscreenEditor)}
            aria-label="Toggle fullscreen editor"
            className="rounded p-1.5 text-[#94A3B8] hover:bg-white/5 hover:text-[#F8FAFC]"
          >
            {fullscreenEditor ? <Minimize2 className="h-4 w-4" /> : <Maximize2 className="h-4 w-4" />}
          </button>
        </div>
      </div>

      {/* Resizable 3-Column IDE Flex/Grid */}
      <div
        ref={splitContainerRef}
        onClick={() => contextMenu && setContextMenu(null)}
        className="flex-1 flex flex-col md:flex-row gap-2 md:gap-0 min-h-0 min-w-0 relative"
      >
        {contextMenu && (
          <div
            style={{ top: contextMenu.y, left: contextMenu.x }}
            className="fixed z-50 w-44 rounded-xl border border-white/15 bg-[#151A24] p-1.5 shadow-2xl text-xs space-y-0.5"
          >
            <button
              type="button"
              onClick={() => {
                void openFile(contextMenu.path);
                setContextMenu(null);
              }}
              className="w-full text-left rounded-lg px-2.5 py-1.5 hover:bg-white/5"
            >
              Open in Editor
            </button>
            <button
              type="button"
              onClick={() => {
                void openFile(contextMenu.path).then(() => setCenterTab('diff'));
                setContextMenu(null);
              }}
              className="w-full text-left rounded-lg px-2.5 py-1.5 hover:bg-white/5"
            >
              Compare Diff
            </button>
            <button
              type="button"
              onClick={() => {
                toggleAttachFile(contextMenu.path);
                setContextMenu(null);
              }}
              className="w-full text-left rounded-lg px-2.5 py-1.5 hover:bg-white/5 text-[#06B6D4]"
            >
              Attach to Chat (@)
            </button>
            <button
              type="button"
              onClick={() => {
                void deleteFile(contextMenu.path);
                setContextMenu(null);
              }}
              className="w-full text-left rounded-lg px-2.5 py-1.5 hover:bg-white/5 text-[#EF4444]"
            >
              Delete File
            </button>
          </div>
        )}

        {/* Left Explorer */}
        {!fullscreenEditor && (
          <div
            style={{ flexBasis: `${explorerWidthPct}%` }}
            className="w-full md:w-auto shrink-0 rounded-lg border border-white/10 bg-[#0E1118] flex flex-col min-h-[240px] md:min-h-0 min-w-0 overflow-hidden"
          >
            <div className="p-2.5 border-b border-white/10 space-y-2">
              <div className="flex items-center justify-between text-xs font-semibold text-[#94A3B8] uppercase">
                <span>Explorer ({files.length})</span>
                <div className="flex items-center gap-1.5">
                  <label className="cursor-pointer hover:text-[#F8FAFC]" title="Add file, screenshot, PDF, or ZIP">
                    <Upload className="h-3.5 w-3.5" />
                    <input
                      type="file"
                      className="hidden"
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        if (f) void handleUploadArtifact(f);
                        e.target.value = '';
                      }}
                    />
                  </label>
                  <button onClick={() => void loadFiles(false)} aria-label="Refresh files" className="hover:text-white">
                    <RefreshCw className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
              <input
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                placeholder="Filter files..."
                className="w-full rounded border border-white/10 bg-[#151A24] px-2 py-1 text-xs text-[#F8FAFC]"
              />
              <form onSubmit={(e) => void createNewFile(e, false)} className="flex gap-1 min-w-0">
                <input
                  value={newFilePath}
                  onChange={(e) => setNewFilePath(e.target.value)}
                  placeholder="src/app.py"
                  className="flex-1 min-w-0 rounded border border-white/10 bg-[#151A24] px-2 py-1 text-xs text-[#F8FAFC] font-mono"
                />
                <button
                  type="button"
                  onClick={(e) => void createNewFile(e, true)}
                  aria-label="Create folder"
                  title="Create folder"
                  className="shrink-0 rounded bg-[#06B6D4]/20 px-2 text-[#67E8F9] hover:bg-[#06B6D4]/30"
                >
                  <FolderPlus className="h-3.5 w-3.5" />
                </button>
                <button
                  type="submit"
                  aria-label="Create file"
                  title="Create file"
                  className="shrink-0 rounded bg-[#8B5CF6]/20 px-2 text-[#C4B5FD] hover:bg-[#8B5CF6]/30"
                >
                  <FilePlus className="h-3.5 w-3.5" />
                </button>
              </form>
            </div>
            <div className="flex-1 overflow-y-auto p-1.5 space-y-0.5">
              {files.length > 0 ? (
                renderTree(fileTree)
              ) : (
                <div className="p-3 space-y-2 text-center">
                  <div className="text-xs text-[#94A3B8]">Empty workspace</div>
                  <div className="text-[11px] text-[#94A3B8]">Create a file/folder above, upload code, or apply a starter template:</div>
                  <div className="flex flex-col gap-1.5 pt-1">
                    <button
                      onClick={() => void applyStarterTemplate('login-ui')}
                      className="rounded border border-white/10 bg-[#151A24] py-1 text-[11px] hover:border-[#8B5CF6]"
                    >
                      + Login UI Template (No AI)
                    </button>
                    <button
                      onClick={() => void applyStarterTemplate('react-web')}
                      className="rounded border border-white/10 bg-[#151A24] py-1 text-[11px] hover:border-[#8B5CF6]"
                    >
                      + React Web Starter
                    </button>
                    <button
                      onClick={() => void applyStarterTemplate('python-api')}
                      className="rounded border border-white/10 bg-[#151A24] py-1 text-[11px] hover:border-[#8B5CF6]"
                    >
                      + Python FastAPI Starter
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        )}

        {!fullscreenEditor && (
          <div
            role="separator"
            aria-orientation="vertical"
            onMouseDown={startResize('left')}
            className="hidden md:block w-1.5 cursor-col-resize hover:bg-[#8B5CF6]/50 transition-colors shrink-0"
          />
        )}

        {/* Center Editor + Diff + Preview + Bottom Console */}
        <div
          style={{ flexBasis: `${centerWidthPct}%` }}
          className="flex-1 flex flex-col gap-2 min-h-[420px] md:min-h-0 min-w-0 overflow-hidden"
        >
          <div className="flex-1 rounded-lg border border-white/10 bg-[#0E1118] flex flex-col min-h-[260px] md:min-h-0 overflow-hidden">
            {/* Tabs */}
            <div className="flex items-center gap-1 overflow-x-auto border-b border-white/10 bg-[#151A24] px-2 py-1">
              {openTabs.map((tabPath) => (
                <div
                  key={tabPath}
                  className={`flex items-center gap-1.5 rounded px-2.5 py-1 text-xs font-mono ${
                    activePath === tabPath
                      ? 'bg-[#090B10] text-[#F8FAFC] border border-white/10'
                      : 'text-[#94A3B8] hover:text-[#F8FAFC]'
                  }`}
                >
                  <button type="button" onClick={() => void openFile(tabPath)} className="truncate max-w-[160px]">
                    {tabPath}
                  </button>
                  {dirtyPaths[tabPath] && <span className="h-1.5 w-1.5 rounded-full bg-[#F59E0B]" />}
                  <button
                    type="button"
                    aria-label={`Close ${tabPath}`}
                    onClick={() => closeTab(tabPath)}
                    className="hover:text-[#EF4444]"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </div>
              ))}
              {openTabs.length === 0 && (
                <span className="px-2 py-1 text-xs text-[#94A3B8]">No file open</span>
              )}
            </div>

            {centerTab === 'editor' ? (
              <div className="flex-1 min-h-0 relative">
                {openTabs.length === 0 ? (
                  <div className="flex h-full flex-col items-center justify-center p-6 text-center space-y-4">
                    <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-[#8B5CF6]/20 to-[#06B6D4]/20 border border-[#8B5CF6]/30">
                      <Sparkles className="h-6 w-6 text-[#8B5CF6]" />
                    </div>
                    <div className="space-y-1 max-w-sm">
                      <h3 className="text-sm font-semibold text-[#F8FAFC]">DevMind AI Development Editor</h3>
                      <p className="text-xs text-[#94A3B8]">
                        Select a file from Explorer, apply a starter template, or describe what to build in Agent Chat.
                      </p>
                    </div>
                    <div className="grid grid-cols-2 gap-2 text-[11px] text-[#94A3B8] font-mono">
                      <div className="rounded-lg border border-white/10 bg-[#151A24] px-3 py-1.5">
                        Ctrl+S · Save File
                      </div>
                      <div className="rounded-lg border border-white/10 bg-[#151A24] px-3 py-1.5">
                        Ctrl+K · Command Palette
                      </div>
                      <div className="rounded-lg border border-white/10 bg-[#151A24] px-3 py-1.5">
                        Ctrl+Enter · Send Prompt
                      </div>
                      <div className="rounded-lg border border-white/10 bg-[#151A24] px-3 py-1.5">
                        @ · Attach File Context
                      </div>
                    </div>
                  </div>
                ) : (
                  <Editor
                    height="100%"
                    language={currentLang}
                    theme={theme === 'dark' ? 'vs-dark' : 'light'}
                    value={editorContent}
                    onChange={(val) => {
                      setEditorContent(val ?? '');
                      if (activePath) {
                        setDirtyPaths((d) => ({ ...d, [activePath]: true }));
                      }
                    }}
                    options={{
                      minimap: { enabled: false },
                      fontSize: 13,
                      fontFamily: 'JetBrains Mono, monospace',
                      automaticLayout: true,
                    }}
                  />
                )}
              </div>
            ) : centerTab === 'diff' ? (
              <div className="flex-1 min-h-0 flex flex-col">
                <div className="border-b border-white/10 bg-[#151A24] px-3 py-1.5 text-[11px] font-mono text-[#94A3B8]">
                  {activePath ? `Comparing previous version vs current (${activePath})` : 'Open a file to compare versions'}
                </div>
                <div className="flex-1 min-h-0">
                  <DiffEditor
                    height="100%"
                    language={currentLang}
                    theme={theme === 'dark' ? 'vs-dark' : 'light'}
                    original={previousContent}
                    modified={editorContent}
                    options={{ readOnly: true, renderSideBySide: true, fontSize: 12 }}
                  />
                </div>
              </div>
            ) : (
              <div className="flex-1 flex flex-col bg-[#090B10] p-3">
                <div className="flex items-center justify-between mb-2 text-xs">
                  <span className="font-mono text-[#06B6D4]">
                    Isolated Sandboxed Preview (Not Production)
                  </span>
                  <div className="flex gap-1">
                    <a
                      href={`/preview/${projectId}`}
                      target="_blank"
                      rel="noopener noreferrer"
                      title="Open Full Page in Chrome"
                      className="inline-flex items-center gap-1 px-2 py-1 rounded bg-[#06B6D4]/20 text-[#06B6D4] hover:bg-[#06B6D4]/30 font-medium"
                    >
                      <ExternalLink className="h-3.5 w-3.5" /> Full Page
                    </a>
                    <button onClick={() => setPreviewNonce((n) => n + 1)} className="p-1 rounded bg-[#151A24]" title="Refresh preview">
                      <RefreshCw className="h-3.5 w-3.5" />
                    </button>
                    <button onClick={() => setPreviewViewport('desktop')} className="p-1 rounded bg-[#151A24]">
                      <Monitor className="h-3.5 w-3.5" />
                    </button>
                    <button onClick={() => setPreviewViewport('tablet')} className="p-1 rounded bg-[#151A24]">
                      <Tablet className="h-3.5 w-3.5" />
                    </button>
                    <button onClick={() => setPreviewViewport('mobile')} className="p-1 rounded bg-[#151A24]">
                      <Smartphone className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
                <div className="flex-1 flex justify-center overflow-auto bg-[#151A24] rounded p-2 relative">
                  {previewLoading && (
                    <div className="absolute inset-0 flex items-center justify-center bg-[#090B10]/70 text-xs font-mono text-[#06B6D4] z-10">
                      Compiling live workspace preview...
                    </div>
                  )}
                  {previewError ? (
                    <div className="m-auto max-w-md rounded-xl border border-[#EF4444]/40 bg-[#EF4444]/10 p-4 text-xs text-[#FCA5A5] space-y-2">
                      <div className="font-semibold">Preview Error</div>
                      <div className="font-mono">{previewError}</div>
                      <button
                        type="button"
                        onClick={() => setPreviewNonce((n) => n + 1)}
                        className="rounded bg-[#8B5CF6] px-3 py-1 text-white"
                      >
                        Retry Preview
                      </button>
                    </div>
                  ) : (
                    <iframe
                      key={previewNonce}
                      title="Application Preview"
                      sandbox="allow-scripts"
                      srcDoc={previewHtml}
                      className={`bg-white rounded border border-white/10 h-full transition-all ${
                        previewViewport === 'desktop'
                          ? 'w-full'
                          : previewViewport === 'tablet'
                            ? 'w-[768px]'
                            : 'w-[375px]'
                      }`}
                    />
                  )}
                </div>
              </div>
            )}
          </div>

          {/* Bottom Console */}
          {!fullscreenEditor && (
            <div className="h-44 rounded-lg border border-white/10 bg-[#0E1118] flex flex-col min-w-0 overflow-hidden">
              <div className="flex items-center justify-between gap-2 border-b border-white/10 bg-[#151A24] px-3 py-1.5 text-xs">
                <div className="flex gap-3 shrink-0">
                  {(['terminal', 'events', 'problems'] as const).map((t) => (
                    <button
                      key={t}
                      onClick={() => setBottomTab(t)}
                      className={`capitalize ${bottomTab === t ? 'text-[#06B6D4] font-semibold' : 'text-[#94A3B8]'}`}
                    >
                      {t}
                    </button>
                  ))}
                </div>
                <span className="font-mono text-[10px] text-[#94A3B8] flex items-center gap-1 truncate">
                  <TerminalIcon className="h-3 w-3 shrink-0" /> <span className="truncate">Sandbox</span>
                </span>
              </div>
              {bottomTab === 'terminal' ? (
                <div className="flex-1 flex flex-col p-2 min-h-0 min-w-0 gap-1.5">
                  <div className="flex-1 min-h-0 rounded border border-white/10 overflow-hidden">
                    <SandboxTerminal
                      logs={terminalOutput}
                      theme={theme}
                      onExecuteCommand={(cmd) => void runSandboxCommand(cmd)}
                    />
                  </div>
                  <div className="flex gap-1.5 min-w-0">
                    <input
                      aria-label="Sandbox command"
                      placeholder="pytest -q"
                      value={terminalCmd}
                      onChange={(e) => setTerminalCmd(e.target.value)}
                      onKeyDown={(e) => e.key === 'Enter' && void runSandboxCommand()}
                      className="flex-1 min-w-0 rounded border border-white/10 bg-[#151A24] px-2.5 py-1 font-mono text-xs text-[#F8FAFC]"
                    />
                    <button
                      onClick={() => void runSandboxCommand()}
                      className="shrink-0 rounded bg-[#8B5CF6] px-3 py-1 text-xs font-medium text-white"
                    >
                      Execute
                    </button>
                  </div>
                </div>
              ) : bottomTab === 'events' ? (
                <div className="flex-1 overflow-y-auto p-2 font-mono text-[11px] space-y-1">
                  {liveEvents.map((ev, i) => (
                    <div key={i} className="text-[#94A3B8]">
                      <span className="text-[#06B6D4]">{String(ev.event_type)}</span> ·{' '}
                      {JSON.stringify(ev.payload)}
                    </div>
                  ))}
                  {liveEvents.length === 0 && <div className="text-[#94A3B8]">No live WebSocket events yet.</div>}
                </div>
              ) : (
                <div className="flex-1 overflow-y-auto p-2 text-xs text-[#94A3B8]">
                  Open Security & Code Review Center to inspect static & review findings.
                </div>
              )}
            </div>
          )}
        </div>

        {!fullscreenEditor && (
          <div
            role="separator"
            aria-orientation="vertical"
            onMouseDown={startResize('right')}
            className="hidden md:block w-1.5 cursor-col-resize hover:bg-[#8B5CF6]/50 transition-colors shrink-0"
          />
        )}

        {/* Right Antigravity-Style Multi-Turn Chat & Agent Timeline */}
        {!fullscreenEditor && (
          <div
            style={{ flexBasis: `${chatWidthPct}%` }}
            className="w-full md:w-auto shrink-0 rounded-lg border border-white/10 bg-[#0E1118] flex flex-col min-h-[360px] md:min-h-0 min-w-0 overflow-hidden"
          >
            <div className="border-b border-white/10 bg-[#151A24] px-3 py-2 flex items-center justify-between gap-2 text-xs font-semibold">
              <span className="flex items-center gap-1.5 truncate">
                <Bot className="h-4 w-4 shrink-0 text-[#8B5CF6]" />
                <span className="truncate">Agent Chat</span>
              </span>
              <div className="flex shrink-0 rounded bg-[#0E1118] p-0.5 text-[10px]">
                <button
                  type="button"
                  onClick={() => setAssistantMode('chat')}
                  className={`rounded px-2 py-0.5 whitespace-nowrap ${assistantMode === 'chat' ? 'bg-[#8B5CF6] text-white' : 'text-[#94A3B8]'}`}
                >
                  Chat
                </button>
                <button
                  type="button"
                  onClick={() => setAssistantMode('agent')}
                  className={`rounded px-2 py-0.5 whitespace-nowrap ${assistantMode === 'agent' ? 'bg-[#8B5CF6] text-white' : 'text-[#94A3B8]'}`}
                >
                  Pipeline
                </button>
              </div>
            </div>

            <div className="flex-1 overflow-y-auto p-3 space-y-4">
              {chronologicalWorkflows.length === 0 && (
                <div className="rounded-lg border border-white/10 bg-[#151A24] p-4 space-y-3 text-xs text-[#94A3B8]">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-[#F8FAFC] flex items-center gap-1.5">
                      <Sparkles className="h-3.5 w-3.5 text-[#8B5CF6]" /> DevMind AI Engineering Assistant
                    </span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-mono ${
                        providerStatus?.providers.some(
                          (p) => p.configured && p.provider !== 'openai',
                        ) || providerStatus?.ollama_live
                          ? 'bg-[#22C55E]/15 text-[#22C55E]'
                          : 'bg-[#F59E0B]/15 text-[#F59E0B]'
                      }`}
                    >
                      {providerStatus?.providers.some((p) => p.configured) || providerStatus?.ollama_live
                        ? 'Gateway Configured'
                        : 'Setup Required'}
                    </span>
                  </div>
                  <p>
                    Use <strong>Chat</strong> for fast Antigravity-style code generation into this workspace, or{' '}
                    <strong>Pipeline</strong> for 18-agent planning, approvals, testing, and docs.
                  </p>
                  <div className="space-y-1.5 pt-1">
                    <div className="text-[10px] font-semibold uppercase tracking-wider text-[#94A3B8]">
                      Quick Build Prompts
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {[
                        'Build a modern Login & Signup UI',
                        'Build an interactive Calculator web app',
                        'Create a Python FastAPI CRUD API with pytest',
                        'Explain and improve this codebase',
                      ].map((sample) => (
                        <button
                          key={sample}
                          type="button"
                          onClick={() => setPromptInput(sample)}
                          className="rounded-lg border border-white/10 bg-[#0E1118] px-2.5 py-1 text-[11px] text-[#E2E8F0] hover:border-[#8B5CF6]/50 transition"
                        >
                          {sample}
                        </button>
                      ))}
                    </div>
                  </div>
                  {providerStatus &&
                    !providerStatus.providers.some(
                      (p) => p.configured && p.provider !== 'openai',
                    ) &&
                    !providerStatus.ollama_live && (
                      <div className="rounded-lg border border-[#F59E0B]/30 bg-[#F59E0B]/10 p-3 space-y-2 text-[11px]">
                        <div className="font-semibold text-[#F59E0B]">
                          Connect a Free AI Key or Local Ollama to Generate Code
                        </div>
                        <div className="text-[#94A3B8]">
                          Get a free key from{' '}
                          <a
                            href="https://aistudio.google.com/apikey"
                            target="_blank"
                            rel="noreferrer"
                            className="text-[#06B6D4] underline"
                          >
                            Google AI Studio (Gemini)
                          </a>{' '}
                          or{' '}
                          <a
                            href="https://console.groq.com/keys"
                            target="_blank"
                            rel="noreferrer"
                            className="text-[#06B6D4] underline"
                          >
                            Groq Free Tier
                          </a>{' '}
                          and paste it below (stored encrypted in your Settings Vault):
                        </div>
                        <div className="flex gap-1.5 min-w-0">
                          <select
                            value={quickProvider}
                            onChange={(e) => setQuickProvider(e.target.value as any)}
                            className="rounded border border-white/10 bg-[#0E1118] px-2 py-1 text-[11px] shrink-0"
                          >
                            <option value="gemini">Gemini</option>
                            <option value="groq">Groq</option>
                            <option value="openrouter">OpenRouter</option>
                            <option value="openai">OpenAI</option>
                            <option value="anthropic">Anthropic</option>
                          </select>
                          <input
                            type="password"
                            value={quickApiKey}
                            onChange={(e) => setQuickApiKey(e.target.value)}
                            placeholder="Paste API key..."
                            className="flex-1 min-w-0 rounded border border-white/10 bg-[#0E1118] px-2 py-1 text-[11px]"
                          />
                        </div>
                        <button
                          type="button"
                          onClick={(e) => void handleSaveQuickKey(e)}
                          disabled={savingQuickKey || !quickApiKey.trim()}
                          className="w-full rounded bg-[#8B5CF6] px-2.5 py-1.5 text-[11px] font-medium text-white disabled:opacity-50"
                        >
                          {savingQuickKey ? 'Testing...' : 'Save & Test Key'}
                        </button>
                      </div>
                    )}
                </div>
              )}

              {chronologicalWorkflows.map((wf) => {
                const execs = agentExecutions.filter((e) => e.workflow_id === wf.id).reverse();
                const explanation = String((wf.architecture_json as any)?.explanation || '');
                const filesWritten = ((wf.architecture_json as any)?.files_written as string[] | undefined) || [];
                const showSteps = expandedSteps[wf.id];

                return (
                  <motion.div
                    key={wf.id}
                    initial={{ opacity: 0, y: 8 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ duration: 0.2 }}
                    className="space-y-2"
                  >
                    {/* User Prompt */}
                    <div className="rounded-lg border border-[#8B5CF6]/30 bg-[#8B5CF6]/10 p-2.5 text-xs">
                      <div className="flex items-center justify-between mb-1">
                        <span className="font-mono text-[10px] uppercase text-[#C4B5FD]">
                          You · {wf.workflow_type}
                        </span>
                        <span
                          className={`rounded px-1.5 py-0.5 font-mono text-[10px] ${
                            wf.status === 'completed'
                              ? 'bg-[#22C55E]/20 text-[#86EFAC]'
                              : wf.status === 'failed'
                                ? 'bg-[#EF4444]/20 text-[#FCA5A5]'
                                : 'bg-[#06B6D4]/20 text-[#06B6D4]'
                          }`}
                        >
                          {wf.status}
                        </span>
                      </div>
                      <p className="text-[#F8FAFC] whitespace-pre-wrap">{wf.user_request}</p>
                    </div>

                    {/* Collapsible Agent Steps */}
                    {execs.length > 0 && (
                      <div className="rounded-lg border border-white/10 bg-[#151A24] px-2.5 py-1.5 text-[11px]">
                        <button
                          type="button"
                          onClick={() => setExpandedSteps((s) => ({ ...s, [wf.id]: !s[wf.id] }))}
                          className="flex w-full items-center justify-between text-[#94A3B8] hover:text-[#F8FAFC]"
                        >
                          <span className="font-mono">
                            Thought / Agent Steps ({execs.length}) · {wf.total_tokens} tok
                          </span>
                          {showSteps ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
                        </button>
                        {showSteps && (
                          <div className="mt-2 space-y-1.5 border-t border-white/10 pt-2">
                            {execs.map((ex) => (
                              <div key={ex.id} className="font-mono text-[10px] text-[#94A3B8]">
                                <span className="text-[#06B6D4]">{ex.agent_role}</span> · {ex.status} · {ex.duration_ms}ms
                                {ex.error_message && <div className="text-[#FCA5A5]">{ex.error_message}</div>}
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    )}

                    {/* Assistant Reply */}
                    {explanation && (
                      <div className={`rounded-lg border border-white/10 bg-[#151A24] p-3 text-xs prose ${theme === 'dark' ? 'prose-invert' : ''} prose-xs max-w-none`}>
                        <ReactMarkdown remarkPlugins={[remarkGfm]}>{explanation}</ReactMarkdown>
                      </div>
                    )}

                    {/* Edited / Created File Chips */}
                    {filesWritten.length > 0 && (
                      <div className="flex flex-wrap gap-1.5">
                        {filesWritten.map((fpath) => (
                          <button
                            key={fpath}
                            onClick={() => void openFile(fpath)}
                            className="inline-flex items-center gap-1 rounded border border-[#22C55E]/40 bg-[#22C55E]/10 px-2 py-0.5 font-mono text-[11px] text-[#86EFAC]"
                          >
                            <FileCode2 className="h-3 w-3" /> {fpath}
                          </button>
                        ))}
                      </div>
                    )}

                    {/* Plan Approval Gate */}
                    {wf.status === 'waiting_for_approval' && (
                      <div className="rounded-lg border border-[#F59E0B]/40 bg-[#F59E0B]/10 p-3 text-xs space-y-2">
                        <div className="font-semibold text-[#FCD34D]">Plan Approval Required</div>
                        <div className="space-y-1">
                          {(wf.plan_json?.tasks as Array<Record<string, any>> | undefined)?.map((t, idx) => (
                            <div key={idx} className="font-mono text-[11px] text-[#F8FAFC]">
                              • {t.title} ({t.assigned_agent})
                            </div>
                          ))}
                        </div>
                        <div className="flex gap-2 pt-1">
                          <button
                            onClick={() => void approveWorkflow(wf.id)}
                            disabled={runningWorkflow}
                            className="flex-1 inline-flex items-center justify-center gap-1 rounded bg-[#22C55E] py-1.5 font-semibold text-black"
                          >
                            <Check className="h-3.5 w-3.5" /> Approve & Generate Code
                          </button>
                          <button
                            onClick={() => void cancelWorkflow(wf.id)}
                            className="inline-flex items-center justify-center gap-1 rounded border border-[#EF4444]/40 px-2.5 py-1.5 text-[#FCA5A5]"
                          >
                            <XCircle className="h-3.5 w-3.5" /> Cancel
                          </button>
                        </div>
                      </div>
                    )}

                    {/* Provider Error Box + Inline Quick Key Recovery */}
                    {wf.error_message && (
                      <div className="rounded-lg bg-[#EF4444]/10 border border-[#EF4444]/30 p-3 text-xs space-y-2.5">
                        <div className="flex items-center justify-between gap-2 font-semibold text-[#FCA5A5]">
                          <span className="flex items-center gap-1.5">
                            <AlertTriangle className="h-4 w-4 shrink-0" /> AI Provider Error
                          </span>
                          <button
                            type="button"
                            onClick={() => setPromptInput(wf.user_request)}
                            className="rounded border border-[#8B5CF6]/40 bg-[#8B5CF6]/20 px-2 py-0.5 text-[10px] font-medium text-[#C4B5FD] hover:bg-[#8B5CF6]/30"
                          >
                            Load Prompt
                          </button>
                        </div>
                        <p className="font-mono text-[11px] text-[#FCA5A5] break-words">{wf.error_message}</p>
                        {wf.error_message.includes('429') && (
                          <div className="rounded bg-[#0E1118]/80 px-2.5 py-2 text-[11px] text-[#94A3B8]">
                            Your environment OpenAI key has $0 quota remaining. Paste a free{' '}
                            <span className="font-semibold text-[#F8FAFC]">Gemini</span> or{' '}
                            <span className="font-semibold text-[#F8FAFC]">Groq</span> API key below, or switch the toolbar provider to Local Ollama.
                          </div>
                        )}
                        <div className="border-t border-[#EF4444]/20 pt-2 space-y-2">
                          <div className="text-[11px] text-[#94A3B8]">
                            Add a working API key (Gemini / Groq free tier / OpenRouter / OpenAI) right here:
                          </div>
                          <div className="flex flex-col gap-1.5">
                            <div className="flex gap-1.5 min-w-0">
                              <select
                                value={quickProvider}
                                onChange={(e) => setQuickProvider(e.target.value as any)}
                                className="rounded border border-white/10 bg-[#0E1118] px-2 py-1 text-[11px] shrink-0"
                              >
                                <option value="gemini">Gemini</option>
                                <option value="groq">Groq</option>
                                <option value="openrouter">OpenRouter</option>
                                <option value="openai">OpenAI</option>
                                <option value="anthropic">Anthropic</option>
                              </select>
                              <input
                                type="password"
                                value={quickApiKey}
                                onChange={(e) => setQuickApiKey(e.target.value)}
                                placeholder="Paste API key..."
                                className="flex-1 min-w-0 rounded border border-white/10 bg-[#0E1118] px-2 py-1 text-[11px]"
                              />
                            </div>
                            <button
                              type="button"
                              onClick={(e) => void handleSaveQuickKey(e)}
                              disabled={savingQuickKey || !quickApiKey.trim()}
                              className="w-full rounded bg-[#8B5CF6] px-2.5 py-1.5 text-[11px] font-medium text-white disabled:opacity-50"
                            >
                              {savingQuickKey ? 'Testing...' : 'Save & Test Key'}
                            </button>
                          </div>
                          <button
                            type="button"
                            onClick={() => navigate('/settings')}
                            className="inline-flex items-center gap-1 text-[11px] text-[#06B6D4] hover:underline"
                          >
                            <Settings className="h-3 w-3" /> Open Full Settings Page
                          </button>
                        </div>
                      </div>
                    )}
                  </motion.div>
                );
              })}
              {runningWorkflow && (
                <motion.div
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  className="rounded-lg border border-[#8B5CF6]/30 bg-[#8B5CF6]/10 p-3 flex items-center gap-2 text-xs text-[#C4B5FD] font-mono"
                >
                  <span className="h-2 w-2 rounded-full bg-[#8B5CF6] animate-ping" />
                  <span>Agents thinking & generating...</span>
                </motion.div>
              )}
              <div ref={chatEndRef} />
            </div>

            {/* Prompt Input + Attached Context Chips */}
            <form onSubmit={handleSendAssistant} className="border-t border-white/10 p-3 space-y-2">
              {(contextFiles.length > 0 || activePath) && (
                <div className="flex flex-wrap items-center gap-1 text-[10px]">
                  <span className="text-[#94A3B8]">Context:</span>
                  {(contextFiles.length > 0 ? contextFiles : activePath ? [activePath] : []).map((cf) => (
                    <span
                      key={cf}
                      className="inline-flex items-center gap-1 rounded bg-[#151A24] border border-white/10 px-1.5 py-0.5 font-mono text-[#06B6D4]"
                    >
                      @{cf}
                      {contextFiles.includes(cf) && (
                        <button type="button" onClick={() => toggleAttachFile(cf)}>
                          <X className="h-2.5 w-2.5" />
                        </button>
                      )}
                    </span>
                  ))}
                </div>
              )}

              {assistantMode === 'agent' && (
                <select
                  aria-label="Workflow intent"
                  value={workflowTypeChoice}
                  onChange={(e) => setWorkflowTypeChoice(e.target.value)}
                  className="w-full rounded border border-white/10 bg-[#151A24] px-2 py-1 text-[11px] text-[#F8FAFC]"
                >
                  <option value="">Intent: Auto-Detect</option>
                  <option value="build_app">Build Application</option>
                  <option value="add_feature">Add Feature</option>
                  <option value="fix_bug">Fix Bug</option>
                  <option value="explain_code">Explain Code</option>
                  <option value="generate_tests">Generate Tests</option>
                  <option value="review_repo">Security & Code Review</option>
                  <option value="generate_docs">Generate Docs</option>
                </select>
              )}

              <textarea
                rows={3}
                value={promptInput}
                onChange={(e) => setPromptInput(e.target.value)}
                onKeyDown={(e) => {
                  if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
                    e.preventDefault();
                    void handleSendAssistant(e);
                  }
                }}
                placeholder={
                  assistantMode === 'chat'
                    ? 'Ask about @files or say "build login page in src/Login.tsx" (Ctrl+Enter)...'
                    : 'Describe app to plan, approve, build, test, and document (Ctrl+Enter)...'
                }
                className="w-full rounded-lg border border-white/10 bg-[#151A24] p-2 text-xs text-[#F8FAFC]"
              />
              <button
                type="submit"
                disabled={runningWorkflow}
                className="w-full rounded-lg bg-[#8B5CF6] py-2 text-xs font-semibold text-white hover:bg-[#7C3AED] disabled:opacity-50"
              >
                {runningWorkflow
                  ? 'Executing...'
                  : assistantMode === 'chat'
                    ? 'Send to Assistant'
                    : 'Dispatch Engineering Pipeline'}
              </button>
            </form>
          </div>
        )}
      </div>
      {projectId && (
        <WorkspaceShipModal
          open={shipModalOpen}
          onClose={() => setShipModalOpen(false)}
          projectId={projectId}
          onFilesUpdated={() => loadFiles(false)}
        />
      )}
    </div>
  );
}
