import { useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, CheckCircle2, GitBranch, GitCommit, GitPullRequest, Import, KeyRound, Link2, UploadCloud, XCircle } from 'lucide-react';
import { api, formatApiError } from '@/services/api';
import { useAppStore } from '@/store/useAppStore';

export function GitPage() {
  const activeProjectId = useAppStore((s) => s.activeProjectId);
  const addToast = useAppStore((s) => s.addToast);
  const queryClient = useQueryClient();

  const [branchName, setBranchName] = useState('');
  const [commitMsg, setCommitMsg] = useState('');
  const [importRepo, setImportRepo] = useState('');
  const [importBranch, setImportBranch] = useState('main');
  const [prTitle, setPrTitle] = useState('');
  const [prBody, setPrBody] = useState('');
  const [prHead, setPrHead] = useState('');
  const [prBase, setPrBase] = useState('main');

  const [ghUser, setGhUser] = useState('');
  const [ghPat, setGhPat] = useState('');
  const [targetRepo, setTargetRepo] = useState('');

  const { data: projectData } = useQuery({
    queryKey: ['project', activeProjectId],
    enabled: Boolean(activeProjectId),
    queryFn: async () => (await api.get(`/projects/${activeProjectId}`)).data,
  });

  useEffect(() => {
    if (projectData?.github_repo) {
      setTargetRepo(projectData.github_repo);
    }
  }, [projectData?.github_repo]);

  const { data: ghConn } = useQuery({
    queryKey: ['github-connection'],
    queryFn: async () => (await api.get('/github/connection')).data,
  });

  const { data: statusData } = useQuery({
    queryKey: ['git-status', activeProjectId],
    enabled: Boolean(activeProjectId),
    queryFn: async () => (await api.get(`/github/${activeProjectId}/status`)).data,
  });

  const { data: diffsData } = useQuery({
    queryKey: ['git-diffs', activeProjectId],
    enabled: Boolean(activeProjectId),
    queryFn: async () => (await api.get(`/github/${activeProjectId}/diffs`)).data.diffs,
  });

  const { data: approvals = [] } = useQuery<Array<Record<string, any>>>({
    queryKey: ['approvals', activeProjectId],
    enabled: Boolean(activeProjectId),
    queryFn: async () => (await api.get(`/workflows/approvals/${activeProjectId}`)).data.approvals || [],
  });

  const gitApprovals = approvals.filter(
    (a) => (a.action_type === 'remote_git_push' || a.action_type === 'github_pull_request') && a.status === 'pending',
  );

  const handleConnectGitHub = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ghUser.trim() || !ghPat.trim()) return;
    try {
      await api.post('/github/connect', { username: ghUser.trim(), access_token: ghPat.trim() });
      setGhPat('');
      await queryClient.invalidateQueries({ queryKey: ['github-connection'] });
      addToast({ type: 'success', title: 'GitHub PAT Encrypted & Connected', description: `@${ghUser.trim()}` });
    } catch (err) {
      addToast({ type: 'error', title: 'GitHub connect failed', description: formatApiError(err) });
    }
  };

  const handleSaveTargetRepo = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeProjectId || !targetRepo.trim()) return;
    try {
      const res = await api.patch(`/projects/${activeProjectId}`, { github_repo: targetRepo.trim() });
      setTargetRepo(res.data.github_repo || '');
      await queryClient.invalidateQueries({ queryKey: ['project', activeProjectId] });
      addToast({ type: 'success', title: 'Target GitHub Repository Saved', description: res.data.github_repo });
    } catch (err) {
      addToast({ type: 'error', title: 'Save repo failed', description: formatApiError(err) });
    }
  };

  const handleBranch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeProjectId || !branchName.trim()) return;
    try {
      await api.post('/github/branch', { project_id: activeProjectId, branch_name: branchName.trim() });
      setBranchName('');
      await queryClient.invalidateQueries({ queryKey: ['git-status', activeProjectId] });
      addToast({ type: 'success', title: 'Branch switched/created' });
    } catch (err) {
      addToast({ type: 'error', title: 'Branch action failed', description: formatApiError(err) });
    }
  };

  const handleCommit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeProjectId || !commitMsg.trim()) return;
    try {
      await api.post('/github/commit', { project_id: activeProjectId, message: commitMsg.trim() });
      setCommitMsg('');
      await queryClient.invalidateQueries({ queryKey: ['git-status', activeProjectId] });
      addToast({ type: 'success', title: 'Local commit created' });
    } catch (err) {
      addToast({ type: 'error', title: 'Commit failed', description: formatApiError(err) });
    }
  };

  const handleImportRepo = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeProjectId || !importRepo.trim()) return;
    try {
      const res = await api.post('/github/import', {
        project_id: activeProjectId,
        repo_full_name: importRepo.trim(),
        branch: importBranch.trim() || 'main',
      });
      setImportRepo('');
      await queryClient.invalidateQueries({ queryKey: ['git-status', activeProjectId] });
      await queryClient.invalidateQueries({ queryKey: ['project', activeProjectId] });
      addToast({
        type: 'success',
        title: 'GitHub Repo Imported',
        description: `Imported ${res.data.imported_count} files from ${res.data.repo}`,
      });
    } catch (err) {
      addToast({ type: 'error', title: 'GitHub import failed', description: formatApiError(err) });
    }
  };

  const handleRequestPush = async () => {
    if (!activeProjectId) return;
    try {
      const res = await api.post('/github/push', {
        project_id: activeProjectId,
        branch: statusData?.current_branch || 'main',
      });
      await queryClient.invalidateQueries({ queryKey: ['approvals', activeProjectId] });
      addToast({
        type: 'warning',
        title: 'Approval Required for Remote Push',
        description: `Review & approve request ${res.data.approval_id.slice(0, 8)} below to push.`,
      });
    } catch (err) {
      addToast({ type: 'error', title: 'Push request failed', description: formatApiError(err) });
    }
  };

  const handleRequestPR = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeProjectId || !prTitle.trim()) return;
    try {
      const head = prHead.trim() || statusData?.current_branch || 'main';
      const res = await api.post('/github/pull-request', {
        project_id: activeProjectId,
        title: prTitle.trim(),
        body: prBody.trim(),
        head_branch: head,
        base_branch: prBase.trim() || 'main',
      });
      await queryClient.invalidateQueries({ queryKey: ['approvals', activeProjectId] });
      addToast({
        type: 'warning',
        title: 'Approval Required for Pull Request',
        description: `Review & approve request ${res.data.approval_id.slice(0, 8)} below.`,
      });
    } catch (err) {
      addToast({ type: 'error', title: 'PR request failed', description: formatApiError(err) });
    }
  };

  const handleApproveAndExecuteGit = async (approval: Record<string, any>) => {
    if (!activeProjectId) return;
    try {
      await api.post(`/workflows/approvals/${approval.id}/decide`, {
        decision: 'approved',
        comment: 'Explicitly approved by user in Git Control Center',
      });
      if (approval.action_type === 'remote_git_push') {
        const targetBranch =
          Array.isArray(approval.affected_resources) && approval.affected_resources[1]
            ? String(approval.affected_resources[1])
            : statusData?.current_branch || 'main';
        const res = await api.post('/github/push', {
          project_id: activeProjectId,
          branch: targetBranch,
          approval_id: approval.id,
        });
        addToast({
          type: 'success',
          title: 'Remote Push Completed',
          description: `Pushed ${res.data.branch} to ${res.data.repo}`,
        });
      } else if (approval.action_type === 'github_pull_request') {
        const headBranch =
          Array.isArray(approval.affected_resources) && approval.affected_resources[1]
            ? String(approval.affected_resources[1])
            : statusData?.current_branch || 'main';
        const baseBranch =
          Array.isArray(approval.affected_resources) && approval.affected_resources[2]
            ? String(approval.affected_resources[2])
            : 'main';
        const title = String(approval.title || 'AI Updates').replace(/^Approve Pull Request:\s*/i, '');
        const res = await api.post('/github/pull-request', {
          project_id: activeProjectId,
          title,
          body: prBody.trim(),
          head_branch: headBranch,
          base_branch: baseBranch,
          approval_id: approval.id,
        });
        setPrTitle('');
        setPrBody('');
        addToast({
          type: 'success',
          title: 'Pull Request Created',
          description: res.data.html_url || `PR #${res.data.number}`,
        });
      }
      await queryClient.invalidateQueries({ queryKey: ['approvals', activeProjectId] });
      await queryClient.invalidateQueries({ queryKey: ['git-status', activeProjectId] });
    } catch (err) {
      await queryClient.invalidateQueries({ queryKey: ['approvals', activeProjectId] });
      addToast({ type: 'error', title: 'Remote Git action failed', description: formatApiError(err) });
    }
  };

  const handleRejectGitApproval = async (approvalId: string) => {
    if (!activeProjectId) return;
    try {
      await api.post(`/workflows/approvals/${approvalId}/decide`, { decision: 'rejected' });
      await queryClient.invalidateQueries({ queryKey: ['approvals', activeProjectId] });
      addToast({ type: 'warning', title: 'Remote request rejected' });
    } catch (err) {
      addToast({ type: 'error', title: 'Reject failed', description: formatApiError(err) });
    }
  };

  if (!activeProjectId) return <div className="text-sm text-[#94A3B8]">Select a project first.</div>;

  return (
    <div className="space-y-6 max-w-6xl mx-auto">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold flex items-center gap-2">
            <GitBranch className="h-6 w-6 text-[#06B6D4]" /> Git & Version Control Center
          </h1>
          <p className="text-sm text-[#94A3B8]">
            GitHub PAT vault, repository import, branch management, diffs, local commits, and approval-gated pushes/PRs.
          </p>
        </div>
        <button
          onClick={() => void handleRequestPush()}
          className="inline-flex items-center gap-2 rounded-lg border border-[#F59E0B]/40 bg-[#F59E0B]/10 px-4 py-2 text-xs font-semibold text-[#FCD34D]"
        >
          <UploadCloud className="h-4 w-4" /> Request Approved Remote Push
        </button>
      </div>

      {/* GitHub Credentials & Target Remote Repo */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <form onSubmit={handleConnectGitHub} className="rounded-xl border border-white/10 bg-[#151A24] p-4 space-y-2.5">
          <div className="flex items-center justify-between text-xs font-semibold">
            <span className="flex items-center gap-1.5">
              <KeyRound className="h-4 w-4 text-[#8B5CF6]" /> GitHub Personal Access Token
            </span>
            {ghConn?.connected && (
              <span className="inline-flex items-center gap-1 text-[11px] font-mono text-[#22C55E]">
                <CheckCircle2 className="h-3.5 w-3.5" /> Connected (@{ghConn.github_username})
              </span>
            )}
          </div>
          <div className="flex flex-wrap gap-2">
            <input
              value={ghUser}
              onChange={(e) => setGhUser(e.target.value)}
              placeholder="GitHub username"
              className="w-40 rounded-lg border border-white/10 bg-[#0E1118] px-3 py-1.5 text-xs text-[#F8FAFC]"
            />
            <input
              type="password"
              value={ghPat}
              onChange={(e) => setGhPat(e.target.value)}
              placeholder="ghp_... (repo scope)"
              className="flex-1 min-w-[160px] rounded-lg border border-white/10 bg-[#0E1118] px-3 py-1.5 text-xs font-mono text-[#F8FAFC]"
            />
            <button type="submit" className="rounded-lg bg-[#8B5CF6] px-3 py-1.5 text-xs font-medium text-white">
              Save PAT
            </button>
          </div>
        </form>

        <form onSubmit={handleSaveTargetRepo} className="rounded-xl border border-white/10 bg-[#151A24] p-4 space-y-2.5">
          <div className="flex items-center justify-between text-xs font-semibold">
            <span className="flex items-center gap-1.5">
              <Link2 className="h-4 w-4 text-[#06B6D4]" /> Target GitHub Repository (for Push & PR)
            </span>
            {projectData?.github_repo && (
              <span className="font-mono text-[11px] text-[#06B6D4]">{projectData.github_repo}</span>
            )}
          </div>
          <div className="flex gap-2">
            <input
              value={targetRepo}
              onChange={(e) => setTargetRepo(e.target.value)}
              placeholder="owner/repo or https://github.com/owner/repo"
              className="flex-1 rounded-lg border border-white/10 bg-[#0E1118] px-3 py-1.5 text-xs font-mono text-[#F8FAFC]"
            />
            <button type="submit" className="rounded-lg bg-[#06B6D4] px-3.5 py-1.5 text-xs font-semibold text-black">
              Set Target Repo
            </button>
          </div>
        </form>
      </div>

      {/* Pending Remote Push / PR Approvals */}
      {gitApprovals.length > 0 && (
        <div className="rounded-xl border border-[#F59E0B]/40 bg-[#F59E0B]/10 p-4 space-y-2.5 text-xs">
          <div className="font-semibold text-[#FCD34D]">Pending Remote Repository Approvals</div>
          {gitApprovals.map((a) => (
            <div key={a.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-white/10 bg-[#0E1118] px-3 py-2">
              <div>
                <div className="font-semibold text-[#F8FAFC]">{a.title}</div>
                <div className="text-[11px] text-[#94A3B8]">{a.description}</div>
              </div>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => void handleApproveAndExecuteGit(a)}
                  className="inline-flex items-center gap-1 rounded bg-[#22C55E] px-3 py-1 font-semibold text-black"
                >
                  <Check className="h-3.5 w-3.5" /> Approve & Execute
                </button>
                <button
                  type="button"
                  onClick={() => void handleRejectGitApproval(a.id)}
                  className="inline-flex items-center gap-1 rounded border border-[#EF4444]/40 px-2.5 py-1 text-[#FCA5A5]"
                >
                  <XCircle className="h-3.5 w-3.5" /> Reject
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* GitHub Import */}
      <form onSubmit={handleImportRepo} className="rounded-xl border border-white/10 bg-[#151A24] p-4 flex flex-wrap gap-2 items-center">
        <input
          value={importRepo}
          onChange={(e) => setImportRepo(e.target.value)}
          placeholder="Import GitHub repo (owner/repo)"
          className="flex-1 min-w-[200px] rounded-lg border border-white/10 bg-[#0E1118] px-3 py-2 text-xs font-mono text-[#F8FAFC]"
        />
        <input
          value={importBranch}
          onChange={(e) => setImportBranch(e.target.value)}
          placeholder="Branch (main)"
          className="w-32 rounded-lg border border-white/10 bg-[#0E1118] px-3 py-2 text-xs font-mono text-[#F8FAFC]"
        />
        <button type="submit" className="inline-flex items-center gap-1.5 rounded-lg bg-[#06B6D4] px-3.5 py-2 text-xs font-semibold text-black">
          <Import className="h-3.5 w-3.5" /> Import Repo
        </button>
      </form>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <form onSubmit={handleBranch} className="rounded-xl border border-white/10 bg-[#151A24] p-4 flex gap-2">
          <input
            value={branchName}
            onChange={(e) => setBranchName(e.target.value)}
            placeholder="feature/new-module"
            className="flex-1 rounded-lg border border-white/10 bg-[#0E1118] px-3 py-2 text-xs font-mono text-[#F8FAFC]"
          />
          <button type="submit" className="rounded-lg bg-[#8B5CF6] px-3 py-2 text-xs font-medium text-white">
            Switch / Create Branch
          </button>
        </form>
        <form onSubmit={handleCommit} className="rounded-xl border border-white/10 bg-[#151A24] p-4 flex gap-2">
          <input
            value={commitMsg}
            onChange={(e) => setCommitMsg(e.target.value)}
            placeholder="feat: implement validated service"
            className="flex-1 rounded-lg border border-white/10 bg-[#0E1118] px-3 py-2 text-xs text-[#F8FAFC]"
          />
          <button type="submit" className="inline-flex items-center gap-1 rounded-lg bg-[#22C55E] px-3 py-2 text-xs font-semibold text-black">
            <GitCommit className="h-3.5 w-3.5" /> Commit
          </button>
        </form>
      </div>

      {/* Pull Request Preparation */}
      <form onSubmit={handleRequestPR} className="rounded-xl border border-white/10 bg-[#151A24] p-4 space-y-2.5">
        <div className="text-xs font-semibold flex items-center gap-1.5">
          <GitPullRequest className="h-4 w-4 text-[#8B5CF6]" /> Prepare Pull Request (Requires Approval)
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-4 gap-2">
          <input
            value={prTitle}
            onChange={(e) => setPrTitle(e.target.value)}
            placeholder="PR Title (e.g., feat: add auth module)"
            className="rounded-lg border border-white/10 bg-[#0E1118] px-3 py-2 text-xs text-[#F8FAFC]"
          />
          <input
            value={prHead}
            onChange={(e) => setPrHead(e.target.value)}
            placeholder={`Head (${statusData?.current_branch || 'main'})`}
            className="rounded-lg border border-white/10 bg-[#0E1118] px-3 py-2 text-xs font-mono text-[#F8FAFC]"
          />
          <input
            value={prBase}
            onChange={(e) => setPrBase(e.target.value)}
            placeholder="Base (main)"
            className="rounded-lg border border-white/10 bg-[#0E1118] px-3 py-2 text-xs font-mono text-[#F8FAFC]"
          />
          <input
            value={prBody}
            onChange={(e) => setPrBody(e.target.value)}
            placeholder="Summary of changes..."
            className="rounded-lg border border-white/10 bg-[#0E1118] px-3 py-2 text-xs text-[#F8FAFC]"
          />
        </div>
        <button type="submit" className="rounded-lg bg-[#8B5CF6] px-3.5 py-1.5 text-xs font-medium text-white">
          Prepare Approval-Gated PR
        </button>
      </form>

      {statusData && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div className="rounded-xl border border-white/10 bg-[#151A24] p-4 space-y-2">
            <h2 className="text-sm font-semibold">
              Branch: <span className="font-mono text-[#06B6D4]">{statusData.current_branch}</span>
            </h2>
            <div className="space-y-1 text-xs font-mono">
              {statusData.changed_files?.map((c: any) => (
                <div key={c.path} className="rounded bg-[#0E1118] px-2.5 py-1.5 text-[#FCD34D]">
                  {c.code} · {c.path}
                </div>
              ))}
              {statusData.changed_files?.length === 0 && (
                <div className="text-[#94A3B8]">Working tree clean.</div>
              )}
            </div>
          </div>

          <div className="rounded-xl border border-white/10 bg-[#151A24] p-4 space-y-2">
            <h2 className="text-sm font-semibold">Recent Commits</h2>
            <div className="space-y-1 text-xs">
              {statusData.commits?.map((c: any) => (
                <div key={c.hash} className="rounded bg-[#0E1118] px-2.5 py-1.5">
                  <span className="font-mono text-[#8B5CF6]">{c.hash.slice(0, 8)}</span> · {c.message}
                </div>
              ))}
              {statusData.commits?.length === 0 && (
                <div className="text-[#94A3B8]">No commits recorded yet.</div>
              )}
            </div>
          </div>
        </div>
      )}

      {diffsData?.length > 0 && (
        <div className="space-y-3">
          <h2 className="text-sm font-semibold">Version Differences</h2>
          {diffsData.map((d: any) => (
            <div key={d.path} className="rounded-xl border border-white/10 bg-[#151A24] p-4">
              <div className="font-mono text-xs text-[#06B6D4] mb-2">{d.path} (v{d.version})</div>
              <pre className="rounded bg-[#0E1118] p-3 font-mono text-xs text-[#E2E8F0] overflow-x-auto">
                {d.unified_diff || d.new_content}
              </pre>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
