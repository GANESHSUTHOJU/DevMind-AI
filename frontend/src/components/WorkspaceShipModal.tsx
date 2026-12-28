import { useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Check,
  CheckCircle2,
  ExternalLink,
  FileCode2,
  GitBranch,
  GitCommit,
  KeyRound,
  Link2,
  Rocket,
  RotateCcw,
  ShieldAlert,
  UploadCloud,
  X,
  XCircle,
} from 'lucide-react';
import { api, formatApiError } from '@/services/api';
import { useAppStore } from '@/store/useAppStore';

interface WorkspaceShipModalProps {
  open: boolean;
  onClose: () => void;
  projectId: string;
  onFilesUpdated?: () => Promise<void> | void;
}

export function WorkspaceShipModal({ open, onClose, projectId, onFilesUpdated }: WorkspaceShipModalProps) {
  const addToast = useAppStore((s) => s.addToast);
  const queryClient = useQueryClient();

  const [tab, setTab] = useState<'git' | 'deploy'>('git');
  const [ghUser, setGhUser] = useState('');
  const [ghPat, setGhPat] = useState('');
  const [targetRepo, setTargetRepo] = useState('');
  const [commitMsg, setCommitMsg] = useState('feat: ship generated application');
  const [branchName, setBranchName] = useState('');
  const [busyAction, setBusyAction] = useState<string | null>(null);

  const [environment, setEnvironment] = useState<'local' | 'staging' | 'production'>('local');
  const [versionTag, setVersionTag] = useState('v0.1.0');

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  const { data: projectData } = useQuery({
    queryKey: ['project', projectId],
    enabled: open && Boolean(projectId),
    queryFn: async () => (await api.get(`/projects/${projectId}`)).data,
  });

  useEffect(() => {
    if (projectData?.github_repo) {
      setTargetRepo(projectData.github_repo);
    }
  }, [projectData?.github_repo]);

  const { data: ghConn } = useQuery({
    queryKey: ['github-connection'],
    enabled: open,
    queryFn: async () => (await api.get('/github/connection')).data,
  });

  const { data: statusData } = useQuery({
    queryKey: ['git-status', projectId],
    enabled: open && Boolean(projectId),
    queryFn: async () => (await api.get(`/github/${projectId}/status`)).data,
  });

  const { data: readiness } = useQuery<{
    ready_score: number;
    checks: Array<{ name: string; passed: boolean; detail: string }>;
  }>({
    queryKey: ['deployment-readiness', projectId],
    enabled: open && Boolean(projectId),
    queryFn: async () => (await api.get(`/deployments/${projectId}/readiness`)).data,
  });

  const { data: deployments = [] } = useQuery<Array<Record<string, any>>>({
    queryKey: ['deployments', projectId],
    enabled: open && Boolean(projectId),
    queryFn: async () => (await api.get(`/deployments/${projectId}`)).data,
  });

  const { data: approvals = [] } = useQuery<Array<Record<string, any>>>({
    queryKey: ['approvals', projectId],
    enabled: open && Boolean(projectId),
    queryFn: async () => (await api.get(`/workflows/approvals/${projectId}`)).data.approvals || [],
  });

  if (!open) return null;

  const gitApprovals = approvals.filter(
    (a) => (a.action_type === 'remote_git_push' || a.action_type === 'github_pull_request') && a.status === 'pending',
  );
  const prodApprovals = approvals.filter(
    (a) => a.action_type === 'production_deployment' && a.status === 'pending',
  );

  const handleConnectGitHub = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ghUser.trim() || !ghPat.trim()) return;
    setBusyAction('pat');
    try {
      await api.post('/github/connect', { username: ghUser.trim(), access_token: ghPat.trim() });
      setGhPat('');
      await queryClient.invalidateQueries({ queryKey: ['github-connection'] });
      addToast({ type: 'success', title: 'GitHub PAT Saved & Encrypted', description: `@${ghUser.trim()}` });
    } catch (err) {
      addToast({ type: 'error', title: 'GitHub connect failed', description: formatApiError(err) });
    } finally {
      setBusyAction(null);
    }
  };

  const handleSaveTargetRepo = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!targetRepo.trim()) return;
    setBusyAction('repo');
    try {
      const res = await api.patch(`/projects/${projectId}`, { github_repo: targetRepo.trim() });
      setTargetRepo(res.data.github_repo || '');
      await queryClient.invalidateQueries({ queryKey: ['project', projectId] });
      addToast({ type: 'success', title: 'Target Repository Saved', description: res.data.github_repo });
    } catch (err) {
      addToast({ type: 'error', title: 'Save repo failed', description: formatApiError(err) });
    } finally {
      setBusyAction(null);
    }
  };

  const handleBranch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!branchName.trim()) return;
    setBusyAction('branch');
    try {
      await api.post('/github/branch', { project_id: projectId, branch_name: branchName.trim() });
      setBranchName('');
      await queryClient.invalidateQueries({ queryKey: ['git-status', projectId] });
      addToast({ type: 'success', title: 'Branch switched/created' });
    } catch (err) {
      addToast({ type: 'error', title: 'Branch failed', description: formatApiError(err) });
    } finally {
      setBusyAction(null);
    }
  };

  const handleCommit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!commitMsg.trim()) return;
    setBusyAction('commit');
    try {
      await api.post('/github/commit', { project_id: projectId, message: commitMsg.trim() });
      await queryClient.invalidateQueries({ queryKey: ['git-status', projectId] });
      addToast({ type: 'success', title: 'Local commit created', description: commitMsg.trim() });
    } catch (err) {
      addToast({ type: 'error', title: 'Commit failed', description: formatApiError(err) });
    } finally {
      setBusyAction(null);
    }
  };

  const handleRequestPush = async () => {
    setBusyAction('push-req');
    try {
      const res = await api.post('/github/push', {
        project_id: projectId,
        branch: statusData?.current_branch || 'main',
      });
      await queryClient.invalidateQueries({ queryKey: ['approvals', projectId] });
      addToast({
        type: 'warning',
        title: 'Push Approval Requested',
        description: `Approve request ${res.data.approval_id.slice(0, 8)} below to push.`,
      });
    } catch (err) {
      addToast({ type: 'error', title: 'Push request failed', description: formatApiError(err) });
    } finally {
      setBusyAction(null);
    }
  };

  const handleApproveGit = async (approval: Record<string, any>) => {
    setBusyAction(`approve-${approval.id}`);
    try {
      await api.post(`/workflows/approvals/${approval.id}/decide`, {
        decision: 'approved',
        comment: 'Approved inside IDE Workspace',
      });
      if (approval.action_type === 'remote_git_push') {
        const targetBranch =
          Array.isArray(approval.affected_resources) && approval.affected_resources[1]
            ? String(approval.affected_resources[1])
            : statusData?.current_branch || 'main';
        const res = await api.post('/github/push', {
          project_id: projectId,
          branch: targetBranch,
          approval_id: approval.id,
        });
        addToast({ type: 'success', title: 'Pushed to GitHub', description: `${res.data.repo}@${res.data.branch}` });
      }
      await queryClient.invalidateQueries({ queryKey: ['approvals', projectId] });
      await queryClient.invalidateQueries({ queryKey: ['git-status', projectId] });
    } catch (err) {
      await queryClient.invalidateQueries({ queryKey: ['approvals', projectId] });
      addToast({ type: 'error', title: 'Remote push failed', description: formatApiError(err) });
    } finally {
      setBusyAction(null);
    }
  };

  const handleRejectApproval = async (approvalId: string) => {
    setBusyAction(`reject-${approvalId}`);
    try {
      await api.post(`/workflows/approvals/${approvalId}/decide`, { decision: 'rejected' });
      await queryClient.invalidateQueries({ queryKey: ['approvals', projectId] });
      addToast({ type: 'warning', title: 'Approval rejected' });
    } catch (err) {
      addToast({ type: 'error', title: 'Reject failed', description: formatApiError(err) });
    } finally {
      setBusyAction(null);
    }
  };

  const handleGenerateConfigs = async () => {
    setBusyAction('gen-configs');
    try {
      const res = await api.post(`/deployments/${projectId}/generate-configs`);
      await queryClient.invalidateQueries({ queryKey: ['deployment-readiness', projectId] });
      await onFilesUpdated?.();
      addToast({
        type: 'success',
        title: 'Deployment configs generated',
        description: (res.data.generated_files || []).join(', '),
      });
    } catch (err) {
      addToast({ type: 'error', title: 'Generation failed', description: formatApiError(err) });
    } finally {
      setBusyAction(null);
    }
  };

  const handlePrepareDeploy = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusyAction('deploy');
    try {
      if (environment === 'production') {
        const res = await api.post('/deployments/request-production-approval', {
          project_id: projectId,
          environment: 'production',
          version_tag: versionTag,
        });
        await queryClient.invalidateQueries({ queryKey: ['approvals', projectId] });
        addToast({
          type: 'warning',
          title: 'Production Approval Requested',
          description: `Approve request ${res.data.approval_id.slice(0, 8)} below to deploy.`,
        });
        return;
      }
      await api.post('/deployments', {
        project_id: projectId,
        environment,
        version_tag: versionTag,
      });
      await queryClient.invalidateQueries({ queryKey: ['deployments', projectId] });
      addToast({ type: 'success', title: 'Deployment prepared', description: `${environment} (${versionTag})` });
    } catch (err) {
      addToast({ type: 'error', title: 'Deployment failed', description: formatApiError(err) });
    } finally {
      setBusyAction(null);
    }
  };

  const handleApproveProdDeploy = async (approval: Record<string, any>) => {
    setBusyAction(`deploy-approve-${approval.id}`);
    try {
      await api.post(`/workflows/approvals/${approval.id}/decide`, {
        decision: 'approved',
        comment: 'Approved inside IDE Workspace',
      });
      const tag =
        Array.isArray(approval.affected_resources) && approval.affected_resources[2]
          ? String(approval.affected_resources[2])
          : versionTag;
      await api.post('/deployments', {
        project_id: projectId,
        environment: 'production',
        version_tag: tag,
        approval_id: approval.id,
      });
      await queryClient.invalidateQueries({ queryKey: ['approvals', projectId] });
      await queryClient.invalidateQueries({ queryKey: ['deployments', projectId] });
      addToast({ type: 'success', title: 'Production deployment prepared', description: tag });
    } catch (err) {
      addToast({ type: 'error', title: 'Production deploy failed', description: formatApiError(err) });
    } finally {
      setBusyAction(null);
    }
  };

  const handleRollback = async (deploymentId: string) => {
    setBusyAction(`rollback-${deploymentId}`);
    try {
      await api.post(`/deployments/${deploymentId}/rollback`);
      await queryClient.invalidateQueries({ queryKey: ['deployments', projectId] });
      addToast({ type: 'warning', title: 'Deployment rolled back' });
    } catch (err) {
      addToast({ type: 'error', title: 'Rollback failed', description: formatApiError(err) });
    } finally {
      setBusyAction(null);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4"
      role="dialog"
      aria-modal="true"
      aria-label="In-Workspace Git and Deploy"
    >
      <div className="w-full max-w-3xl max-h-[88vh] flex flex-col rounded-2xl border border-white/15 bg-[#151A24] shadow-2xl overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-white/10 bg-[#0E1118] px-5 py-3.5">
          <div className="flex items-center gap-2.5">
            <Rocket className="h-5 w-5 text-[#8B5CF6]" />
            <div>
              <h2 className="text-sm font-bold text-[#F8FAFC]">Workspace Ship Center (Git & Deploy)</h2>
              <p className="text-[11px] text-[#94A3B8]">
                Commit, push to GitHub, generate Docker/CI configs, and deploy directly from your IDE.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close Git and Deploy modal"
            className="rounded-lg p-1.5 text-[#94A3B8] hover:bg-white/5 hover:text-[#F8FAFC]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Section Tabs */}
        <div className="flex items-center gap-2 border-b border-white/10 bg-[#0E1118]/60 px-5 py-2 text-xs">
          <button
            type="button"
            onClick={() => setTab('git')}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-medium transition ${
              tab === 'git' ? 'bg-[#06B6D4] text-black' : 'text-[#94A3B8] hover:text-[#F8FAFC]'
            }`}
          >
            <GitBranch className="h-3.5 w-3.5" /> 1. Git & GitHub Push
          </button>
          <button
            type="button"
            onClick={() => setTab('deploy')}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-medium transition ${
              tab === 'deploy' ? 'bg-[#8B5CF6] text-white' : 'text-[#94A3B8] hover:text-[#F8FAFC]'
            }`}
          >
            <Rocket className="h-3.5 w-3.5" /> 2. Build & Deploy ({readiness?.ready_score ?? 0}%)
          </button>
        </div>

        {/* Scrollable Body */}
        <div className="flex-1 overflow-y-auto p-5 space-y-4 text-xs">
          {tab === 'git' ? (
            <>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <form onSubmit={handleConnectGitHub} className="rounded-xl border border-white/10 bg-[#0E1118] p-3.5 space-y-2">
                  <div className="flex items-center justify-between font-semibold">
                    <span className="flex items-center gap-1.5">
                      <KeyRound className="h-3.5 w-3.5 text-[#8B5CF6]" /> GitHub PAT Vault
                    </span>
                    {ghConn?.connected && (
                      <span className="text-[11px] font-mono text-[#22C55E]">@{ghConn.github_username}</span>
                    )}
                  </div>
                  <div className="flex gap-1.5">
                    <input
                      value={ghUser}
                      onChange={(e) => setGhUser(e.target.value)}
                      placeholder="username"
                      className="w-28 rounded border border-white/10 bg-[#151A24] px-2.5 py-1.5 text-xs"
                    />
                    <input
                      type="password"
                      value={ghPat}
                      onChange={(e) => setGhPat(e.target.value)}
                      placeholder="ghp_... (repo)"
                      className="flex-1 min-w-0 rounded border border-white/10 bg-[#151A24] px-2.5 py-1.5 text-xs font-mono"
                    />
                    <button
                      type="submit"
                      disabled={busyAction === 'pat'}
                      className="rounded bg-[#8B5CF6] px-2.5 py-1.5 font-medium text-white shrink-0"
                    >
                      Save PAT
                    </button>
                  </div>
                </form>

                <form onSubmit={handleSaveTargetRepo} className="rounded-xl border border-white/10 bg-[#0E1118] p-3.5 space-y-2">
                  <div className="flex items-center justify-between font-semibold">
                    <span className="flex items-center gap-1.5">
                      <Link2 className="h-3.5 w-3.5 text-[#06B6D4]" /> Target GitHub Repo
                    </span>
                    {projectData?.github_repo && (
                      <span className="font-mono text-[11px] text-[#06B6D4]">{projectData.github_repo}</span>
                    )}
                  </div>
                  <div className="flex gap-1.5">
                    <input
                      value={targetRepo}
                      onChange={(e) => setTargetRepo(e.target.value)}
                      placeholder="owner/repo"
                      className="flex-1 rounded border border-white/10 bg-[#151A24] px-2.5 py-1.5 text-xs font-mono"
                    />
                    <button
                      type="submit"
                      disabled={busyAction === 'repo'}
                      className="rounded bg-[#06B6D4] px-2.5 py-1.5 font-semibold text-black shrink-0"
                    >
                      Set Repo
                    </button>
                  </div>
                </form>
              </div>

              <div className="rounded-xl border border-white/10 bg-[#0E1118] p-3.5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="font-mono text-xs">
                    Branch: <span className="text-[#06B6D4]">{statusData?.current_branch || 'main'}</span> ·{' '}
                    {statusData?.changed_files?.length || 0} pending changes
                  </div>
                  <form onSubmit={handleBranch} className="flex gap-1.5">
                    <input
                      value={branchName}
                      onChange={(e) => setBranchName(e.target.value)}
                      placeholder="feature/new-branch"
                      className="rounded border border-white/10 bg-[#151A24] px-2.5 py-1 text-xs font-mono"
                    />
                    <button type="submit" className="rounded border border-white/10 bg-[#151A24] px-2.5 py-1 text-xs">
                      Switch/Create
                    </button>
                  </form>
                </div>

                <form onSubmit={handleCommit} className="flex flex-wrap gap-2">
                  <input
                    value={commitMsg}
                    onChange={(e) => setCommitMsg(e.target.value)}
                    placeholder="Commit message..."
                    className="flex-1 min-w-[200px] rounded-lg border border-white/10 bg-[#151A24] px-3 py-1.5 text-xs"
                  />
                  <button
                    type="submit"
                    disabled={busyAction === 'commit'}
                    className="inline-flex items-center gap-1 rounded-lg bg-[#22C55E] px-3.5 py-1.5 font-semibold text-black"
                  >
                    <GitCommit className="h-3.5 w-3.5" /> Commit Changes
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleRequestPush()}
                    disabled={busyAction === 'push-req'}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-[#F59E0B]/40 bg-[#F59E0B]/10 px-3.5 py-1.5 font-semibold text-[#FCD34D]"
                  >
                    <UploadCloud className="h-3.5 w-3.5" /> Request Remote Push
                  </button>
                </form>

                {gitApprovals.length > 0 && (
                  <div className="rounded-lg border border-[#F59E0B]/40 bg-[#F59E0B]/10 p-3 space-y-2">
                    <div className="font-semibold text-[#FCD34D]">Pending Remote Push Approvals</div>
                    {gitApprovals.map((a) => (
                      <div key={a.id} className="flex flex-wrap items-center justify-between gap-2 rounded bg-[#151A24] px-3 py-2">
                        <div>
                          <div className="font-semibold text-[#F8FAFC]">{a.title}</div>
                          <div className="text-[11px] text-[#94A3B8]">{a.description}</div>
                        </div>
                        <div className="flex gap-1.5">
                          <button
                            type="button"
                            onClick={() => void handleApproveGit(a)}
                            className="inline-flex items-center gap-1 rounded bg-[#22C55E] px-2.5 py-1 font-semibold text-black"
                          >
                            <Check className="h-3 w-3" /> Approve & Push
                          </button>
                          <button
                            type="button"
                            onClick={() => void handleRejectApproval(a.id)}
                            className="inline-flex items-center gap-1 rounded border border-[#EF4444]/40 px-2 py-1 text-[#FCA5A5]"
                          >
                            <XCircle className="h-3 w-3" /> Reject
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                {statusData?.commits?.length > 0 && (
                  <div className="space-y-1 max-h-36 overflow-y-auto pt-1">
                    {statusData.commits.slice(0, 6).map((c: any) => (
                      <div key={c.hash} className="flex items-center justify-between rounded bg-[#151A24] px-2.5 py-1.5 font-mono text-[11px]">
                        <span className="truncate">{c.message}</span>
                        <span className="text-[#94A3B8] ml-2 shrink-0">{c.hash.slice(0, 7)}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </>
          ) : (
            <>
              <div className="rounded-xl border border-white/10 bg-[#0E1118] p-3.5 space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold">
                    Readiness Checks ({readiness?.ready_score ?? 0}%)
                  </span>
                  <button
                    type="button"
                    onClick={() => void handleGenerateConfigs()}
                    disabled={busyAction === 'gen-configs'}
                    className="inline-flex items-center gap-1 rounded-lg border border-white/10 bg-[#151A24] px-3 py-1 font-medium text-[#06B6D4]"
                  >
                    <FileCode2 className="h-3.5 w-3.5" />
                    {busyAction === 'gen-configs' ? 'Generating...' : 'Generate Dockerfile & CI'}
                  </button>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  {(readiness?.checks || []).map((c) => (
                    <div key={c.name} className="flex items-start gap-2 rounded bg-[#151A24] px-2.5 py-2">
                      {c.passed ? (
                        <CheckCircle2 className="h-3.5 w-3.5 text-[#22C55E] shrink-0 mt-0.5" />
                      ) : (
                        <ShieldAlert className="h-3.5 w-3.5 text-[#F59E0B] shrink-0 mt-0.5" />
                      )}
                      <div>
                        <div className="font-medium">{c.name}</div>
                        <div className="text-[11px] text-[#94A3B8]">{c.detail}</div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              <form onSubmit={handlePrepareDeploy} className="rounded-xl border border-white/10 bg-[#0E1118] p-3.5 flex flex-wrap items-center gap-2">
                <select
                  aria-label="Workspace deploy environment"
                  value={environment}
                  onChange={(e) => setEnvironment(e.target.value as any)}
                  className="rounded border border-white/10 bg-[#151A24] px-2.5 py-1.5 text-xs"
                >
                  <option value="local">Local Docker</option>
                  <option value="staging">Staging</option>
                  <option value="production">Production (Approval Required)</option>
                </select>
                <input
                  aria-label="Workspace deploy version"
                  value={versionTag}
                  onChange={(e) => setVersionTag(e.target.value)}
                  className="w-28 rounded border border-white/10 bg-[#151A24] px-2.5 py-1.5 text-xs font-mono"
                />
                <button
                  type="submit"
                  disabled={busyAction === 'deploy'}
                  className="rounded-lg bg-[#8B5CF6] px-3.5 py-1.5 font-semibold text-white"
                >
                  {environment === 'production' ? 'Request Prod Approval' : 'Deploy Now'}
                </button>
              </form>

              {prodApprovals.length > 0 && (
                <div className="rounded-lg border border-[#F59E0B]/40 bg-[#F59E0B]/10 p-3 space-y-2">
                  <div className="font-semibold text-[#FCD34D]">Pending Production Approvals</div>
                  {prodApprovals.map((a) => (
                    <div key={a.id} className="flex flex-wrap items-center justify-between gap-2 rounded bg-[#151A24] px-3 py-2">
                      <div>
                        <div className="font-semibold text-[#F8FAFC]">{a.title}</div>
                        <div className="text-[11px] text-[#94A3B8]">{a.description}</div>
                      </div>
                      <div className="flex gap-1.5">
                        <button
                          type="button"
                          onClick={() => void handleApproveProdDeploy(a)}
                          className="inline-flex items-center gap-1 rounded bg-[#22C55E] px-2.5 py-1 font-semibold text-black"
                        >
                          <Check className="h-3 w-3" /> Approve & Deploy
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleRejectApproval(a.id)}
                          className="inline-flex items-center gap-1 rounded border border-[#EF4444]/40 px-2 py-1 text-[#FCA5A5]"
                        >
                          <XCircle className="h-3 w-3" /> Reject
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              <div className="space-y-2 max-h-44 overflow-y-auto">
                {deployments.map((d) => (
                  <div key={d.id} className="rounded-lg border border-white/10 bg-[#0E1118] px-3 py-2 space-y-1">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono text-[#06B6D4]">{d.image_name}</span>
                      <div className="flex items-center gap-2">
                        <span className="rounded bg-[#22C55E]/20 px-2 py-0.5 font-mono text-[11px] text-[#86EFAC]">
                          {d.environment} · {d.status}
                        </span>
                        <button
                          type="button"
                          onClick={() => void handleRollback(d.id)}
                          className="inline-flex items-center gap-1 rounded border border-white/10 bg-[#151A24] px-2 py-0.5 text-[11px] text-[#FCD34D]"
                        >
                          <RotateCcw className="h-3 w-3" /> Rollback
                        </button>
                      </div>
                    </div>
                    {d.endpoint_url && (
                      <a
                        href={`/preview/${projectId}`}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 font-mono text-[11px] text-[#06B6D4] hover:underline"
                      >
                        <ExternalLink className="h-3 w-3" /> Open Live Server (Full Page)
                      </a>
                    )}
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
