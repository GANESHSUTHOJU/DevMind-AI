import { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, ListChecks, XCircle } from 'lucide-react';
import { api, formatApiError } from '@/services/api';
import { useAppStore } from '@/store/useAppStore';
import type { WorkflowItem } from '@/types/api';

export function PlanningPage() {
  const activeProjectId = useAppStore((s) => s.activeProjectId);
  const addToast = useAppStore((s) => s.addToast);
  const queryClient = useQueryClient();
  const [selectedWfId, setSelectedWfId] = useState<string>('');
  const [editedPlanJson, setEditedPlanJson] = useState<string>('');

  const { data: workflows = [] } = useQuery<WorkflowItem[]>({
    queryKey: ['workflows', activeProjectId],
    enabled: Boolean(activeProjectId),
    queryFn: async () => (await api.get(`/workflows/${activeProjectId}`)).data,
  });

  const activeWf = workflows.find((w) => w.id === selectedWfId) || workflows[0];

  const handleSavePlan = async () => {
    if (!activeWf || !editedPlanJson.trim()) return;
    try {
      const parsed = JSON.parse(editedPlanJson);
      await api.patch(`/workflows/${activeWf.id}/plan`, { plan_json: parsed });
      await queryClient.invalidateQueries({ queryKey: ['workflows', activeProjectId] });
      addToast({ type: 'success', title: 'Plan updated' });
    } catch (err: any) {
      addToast({ type: 'error', title: 'Invalid JSON or save error', description: err.message });
    }
  };

  const handleApprove = async () => {
    if (!activeWf) return;
    try {
      await api.post(`/workflows/${activeWf.id}/approve`);
      await queryClient.invalidateQueries({ queryKey: ['workflows', activeProjectId] });
      addToast({ type: 'success', title: 'Plan approved & workflow resumed' });
    } catch (err) {
      addToast({ type: 'error', title: 'Approve failed', description: formatApiError(err) });
    }
  };

  const handleCancel = async () => {
    if (!activeWf) return;
    try {
      await api.post(`/workflows/${activeWf.id}/cancel`);
      await queryClient.invalidateQueries({ queryKey: ['workflows', activeProjectId] });
      addToast({ type: 'warning', title: 'Workflow cancelled' });
    } catch (err) {
      addToast({ type: 'error', title: 'Cancel failed', description: formatApiError(err) });
    }
  };

  if (!activeProjectId) {
    return <div className="text-sm text-[#94A3B8]">Select a project to inspect plans and architecture.</div>;
  }

  return (
    <div className="space-y-6 max-w-6xl mx-auto">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold flex items-center gap-2">
            <ListChecks className="h-6 w-6 text-[#8B5CF6]" /> Intelligent Project Planning
          </h1>
          <p className="text-sm text-[#94A3B8]">
            Review, edit, approve, or reject requirement specifications, architecture contracts, and task DAGs.
          </p>
        </div>
        {workflows.length > 0 && (
          <select
            value={activeWf?.id || ''}
            onChange={(e) => {
              setSelectedWfId(e.target.value);
              setEditedPlanJson('');
            }}
            className="rounded-lg border border-white/10 bg-[#151A24] px-3 py-1.5 text-xs text-[#F8FAFC]"
          >
            {workflows.map((w) => (
              <option key={w.id} value={w.id}>
                {w.workflow_type} · {w.status} ({w.user_request.slice(0, 40)})
              </option>
            ))}
          </select>
        )}
      </div>

      {!activeWf ? (
        <div className="rounded-xl border border-white/10 bg-[#151A24] p-8 text-center text-sm text-[#94A3B8]">
          No workflows yet. Start one from the AI Development Workspace.
        </div>
      ) : (
        <div className="space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-white/10 bg-[#151A24] p-4">
            <div className="text-sm">
              Status: <span className="font-mono text-[#06B6D4]">{activeWf.status}</span> · Stage:{' '}
              <span className="font-mono text-[#C4B5FD]">{activeWf.current_stage}</span>
            </div>
            <div className="flex gap-2">
              {activeWf.status === 'waiting_for_approval' && (
                <button
                  onClick={handleApprove}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-[#22C55E] px-3.5 py-1.5 text-xs font-semibold text-black"
                >
                  <CheckCircle2 className="h-4 w-4" /> Approve Plan
                </button>
              )}
              <button
                onClick={handleCancel}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#EF4444]/40 bg-[#EF4444]/10 px-3 py-1.5 text-xs text-[#FCA5A5]"
              >
                <XCircle className="h-4 w-4" /> Cancel / Reject
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="rounded-xl border border-white/10 bg-[#151A24] p-4">
              <h2 className="text-sm font-semibold mb-2">Requirements & Acceptance Criteria</h2>
              <pre className="rounded bg-[#0E1118] p-3 font-mono text-xs text-[#E2E8F0] overflow-x-auto max-h-72">
                {JSON.stringify(
                  { requirements: activeWf.requirements_json, acceptance_criteria: activeWf.acceptance_criteria_json },
                  null,
                  2,
                )}
              </pre>
            </div>
            <div className="rounded-xl border border-white/10 bg-[#151A24] p-4">
              <h2 className="text-sm font-semibold mb-2">Technical Architecture & Schema</h2>
              <pre className="rounded bg-[#0E1118] p-3 font-mono text-xs text-[#E2E8F0] overflow-x-auto max-h-72">
                {JSON.stringify(activeWf.architecture_json, null, 2)}
              </pre>
            </div>
          </div>

          <div className="rounded-xl border border-white/10 bg-[#151A24] p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold">Editable Development Plan JSON</h2>
              <button
                onClick={handleSavePlan}
                className="rounded-lg bg-[#8B5CF6] px-3 py-1.5 text-xs font-medium text-white"
              >
                Save Plan Edits
              </button>
            </div>
            <textarea
              rows={12}
              value={editedPlanJson || JSON.stringify(activeWf.plan_json, null, 2)}
              onChange={(e) => setEditedPlanJson(e.target.value)}
              className="w-full rounded-lg border border-white/10 bg-[#0E1118] p-3 font-mono text-xs text-[#E2E8F0]"
            />
          </div>
        </div>
      )}
    </div>
  );
}
