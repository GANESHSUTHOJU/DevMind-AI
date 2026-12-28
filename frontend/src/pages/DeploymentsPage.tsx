import { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, CheckCircle2, ExternalLink, FileCode2, Rocket, RotateCcw, ShieldAlert, XCircle } from 'lucide-react';
import { api, formatApiError } from '@/services/api';
import { useAppStore } from '@/store/useAppStore';

export function DeploymentsPage() {
  const activeProjectId = useAppStore((s) => s.activeProjectId);
  const addToast = useAppStore((s) => s.addToast);
  const queryClient = useQueryClient();
  const [environment, setEnvironment] = useState<'local' | 'staging' | 'production'>('local');
  const [versionTag, setVersionTag] = useState('v0.1.0');
  const [generating, setGenerating] = useState(false);

  const { data: deployments = [] } = useQuery<Array<Record<string, any>>>({
    queryKey: ['deployments', activeProjectId],
    enabled: Boolean(activeProjectId),
    queryFn: async () => (await api.get(`/deployments/${activeProjectId}`)).data,
  });

  const { data: readiness } = useQuery<{
    ready_score: number;
    checks: Array<{ name: string; passed: boolean; detail: string }>;
  }>({
    queryKey: ['deployment-readiness', activeProjectId],
    enabled: Boolean(activeProjectId),
    queryFn: async () => (await api.get(`/deployments/${activeProjectId}/readiness`)).data,
  });

  const { data: approvals = [] } = useQuery<Array<Record<string, any>>>({
    queryKey: ['approvals', activeProjectId],
    enabled: Boolean(activeProjectId),
    queryFn: async () => (await api.get(`/workflows/approvals/${activeProjectId}`)).data.approvals || [],
  });

  const prodApprovals = approvals.filter((a) => a.action_type === 'production_deployment' && a.status === 'pending');

  const prepareDeploy = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeProjectId) return;
    try {
      if (environment === 'production') {
        const res = await api.post('/deployments/request-production-approval', {
          project_id: activeProjectId,
          environment: 'production',
          version_tag: versionTag,
        });
        await queryClient.invalidateQueries({ queryKey: ['approvals', activeProjectId] });
        addToast({
          type: 'warning',
          title: 'Production Approval Requested',
          description: `Approve request ${res.data.approval_id.slice(0, 8)} below to deploy.`,
        });
        return;
      }
      await api.post('/deployments', {
        project_id: activeProjectId,
        environment,
        version_tag: versionTag,
      });
      await queryClient.invalidateQueries({ queryKey: ['deployments', activeProjectId] });
      addToast({ type: 'success', title: 'Deployment prepared' });
    } catch (err) {
      addToast({ type: 'error', title: 'Deployment failed', description: formatApiError(err) });
    }
  };

  const handleGenerateConfigs = async () => {
    if (!activeProjectId) return;
    setGenerating(true);
    try {
      const res = await api.post(`/deployments/${activeProjectId}/generate-configs`);
      await queryClient.invalidateQueries({ queryKey: ['deployment-readiness', activeProjectId] });
      addToast({
        type: 'success',
        title: 'Deployment configs generated',
        description: (res.data.generated_files || []).join(', '),
      });
    } catch (err) {
      addToast({ type: 'error', title: 'Generation failed', description: formatApiError(err) });
    } finally {
      setGenerating(false);
    }
  };

  const handleApproveAndDeployProd = async (approval: Record<string, any>) => {
    if (!activeProjectId) return;
    try {
      await api.post(`/workflows/approvals/${approval.id}/decide`, { decision: 'approved', comment: 'Approved in Deployment Center' });
      const tag = Array.isArray(approval.affected_resources) && approval.affected_resources[2] ? String(approval.affected_resources[2]) : versionTag;
      await api.post('/deployments', {
        project_id: activeProjectId,
        environment: 'production',
        version_tag: tag,
        approval_id: approval.id,
      });
      await queryClient.invalidateQueries({ queryKey: ['approvals', activeProjectId] });
      await queryClient.invalidateQueries({ queryKey: ['deployments', activeProjectId] });
      addToast({ type: 'success', title: 'Production deployment prepared', description: tag });
    } catch (err) {
      addToast({ type: 'error', title: 'Production approval failed', description: formatApiError(err) });
    }
  };

  const handleRejectApproval = async (approvalId: string) => {
    if (!activeProjectId) return;
    try {
      await api.post(`/workflows/approvals/${approvalId}/decide`, { decision: 'rejected' });
      await queryClient.invalidateQueries({ queryKey: ['approvals', activeProjectId] });
      addToast({ type: 'warning', title: 'Production deployment rejected' });
    } catch (err) {
      addToast({ type: 'error', title: 'Reject failed', description: formatApiError(err) });
    }
  };

  const handleRollback = async (deploymentId: string) => {
    if (!activeProjectId) return;
    try {
      await api.post(`/deployments/${deploymentId}/rollback`);
      await queryClient.invalidateQueries({ queryKey: ['deployments', activeProjectId] });
      addToast({ type: 'warning', title: 'Deployment rolled back' });
    } catch (err) {
      addToast({ type: 'error', title: 'Rollback failed', description: formatApiError(err) });
    }
  };

  if (!activeProjectId) return <div className="text-sm text-[#94A3B8]">Select a project first.</div>;

  return (
    <div className="space-y-6 max-w-5xl mx-auto">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold flex items-center gap-2">
            <Rocket className="h-6 w-6 text-[#8B5CF6]" /> Deployment Center
          </h1>
          <p className="text-sm text-[#94A3B8]">
            Deployment readiness checks, Dockerfile/CI generation, local deployments, rollback controls, and approval-gated production releases.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void handleGenerateConfigs()}
          disabled={generating}
          className="inline-flex items-center gap-1.5 rounded-xl border border-white/10 bg-[#151A24] px-3.5 py-2 text-xs font-medium text-[#06B6D4] hover:border-[#06B6D4]/50"
        >
          <FileCode2 className="h-3.5 w-3.5" />
          {generating ? 'Generating...' : 'Generate Dockerfile & CI'}
        </button>
      </div>

      {/* Readiness Checklist */}
      {readiness && (
        <div className="rounded-xl border border-white/10 bg-[#151A24] p-4 space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold">Deployment Readiness Checks</span>
            <span className="rounded-full bg-[#8B5CF6]/15 px-2.5 py-0.5 font-mono text-xs text-[#C4B5FD]">
              Readiness: {readiness.ready_score}%
            </span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
            {readiness.checks.map((c) => (
              <div key={c.name} className="rounded-lg border border-white/10 bg-[#0E1118] px-3 py-2 text-xs space-y-0.5">
                <div className="flex items-center gap-1.5 font-medium">
                  {c.passed ? (
                    <CheckCircle2 className="h-3.5 w-3.5 text-[#22C55E] shrink-0" />
                  ) : (
                    <ShieldAlert className="h-3.5 w-3.5 text-[#F59E0B] shrink-0" />
                  )}
                  <span>{c.name}</span>
                </div>
                <div className="text-[11px] text-[#94A3B8]">{c.detail}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Deploy Trigger Form */}
      <form onSubmit={prepareDeploy} className="rounded-xl border border-white/10 bg-[#151A24] p-4 flex flex-wrap gap-3 items-center">
        <select
          aria-label="Deployment environment"
          value={environment}
          onChange={(e) => setEnvironment(e.target.value as any)}
          className="rounded-lg border border-white/10 bg-[#0E1118] px-3 py-2 text-xs text-[#F8FAFC]"
        >
          <option value="local">Local Docker</option>
          <option value="staging">Staging</option>
          <option value="production">Production (Approval Required)</option>
        </select>
        <input
          aria-label="Version tag"
          value={versionTag}
          onChange={(e) => setVersionTag(e.target.value)}
          placeholder="v0.1.0"
          className="rounded-lg border border-white/10 bg-[#0E1118] px-3 py-2 text-xs font-mono text-[#F8FAFC]"
        />
        <button type="submit" className="rounded-lg bg-[#8B5CF6] px-4 py-2 text-xs font-semibold text-white">
          {environment === 'production' ? 'Request Production Approval' : 'Prepare Deployment'}
        </button>
      </form>

      {/* Pending Production Approvals */}
      {prodApprovals.length > 0 && (
        <div className="rounded-xl border border-[#F59E0B]/40 bg-[#F59E0B]/10 p-4 space-y-2.5 text-xs">
          <div className="font-semibold text-[#FCD34D]">Pending Production Deployment Approvals</div>
          {prodApprovals.map((a) => (
            <div key={a.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-white/10 bg-[#0E1118] px-3 py-2">
              <div>
                <div className="font-semibold text-[#F8FAFC]">{a.title}</div>
                <div className="text-[11px] text-[#94A3B8]">{a.description}</div>
              </div>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => void handleApproveAndDeployProd(a)}
                  className="inline-flex items-center gap-1 rounded bg-[#22C55E] px-3 py-1 font-semibold text-black"
                >
                  <Check className="h-3.5 w-3.5" /> Approve & Deploy
                </button>
                <button
                  type="button"
                  onClick={() => void handleRejectApproval(a.id)}
                  className="inline-flex items-center gap-1 rounded border border-[#EF4444]/40 px-2.5 py-1 text-[#FCA5A5]"
                >
                  <XCircle className="h-3.5 w-3.5" /> Reject
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Deployment History */}
      <div className="space-y-3">
        {deployments.map((d) => (
          <div key={d.id} className="rounded-xl border border-white/10 bg-[#151A24] p-4 space-y-2 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-mono text-[#06B6D4]">{d.image_name}</span>
              <div className="flex items-center gap-2">
                <span className="rounded bg-[#22C55E]/20 px-2 py-0.5 font-mono text-[#86EFAC]">
                  {d.environment} · {d.status}
                </span>
                <button
                  type="button"
                  onClick={() => void handleRollback(d.id)}
                  className="inline-flex items-center gap-1 rounded border border-white/10 bg-[#0E1118] px-2.5 py-0.5 text-[11px] text-[#FCD34D] hover:border-[#F59E0B]/50"
                >
                  <RotateCcw className="h-3 w-3" /> Rollback
                </button>
              </div>
            </div>
            <p className="text-[#94A3B8]">{d.logs}</p>
            {d.endpoint_url && (
              <a
                href={`/preview/${activeProjectId}`}
                target="_blank"
                rel="noopener noreferrer"
                className="text-[11px] font-mono text-[#06B6D4] hover:underline inline-flex items-center gap-1"
              >
                <ExternalLink className="h-3 w-3" /> Open Live Server (Full Page)
              </a>
            )}
          </div>
        ))}
        {deployments.length === 0 && (
          <div className="rounded-xl border border-white/10 bg-[#151A24] p-8 text-center text-sm text-[#94A3B8]">
            No deployment records yet.
          </div>
        )}
      </div>
    </div>
  );
}
