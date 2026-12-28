import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, ShieldCheck } from 'lucide-react';
import { api } from '@/services/api';
import { useAppStore } from '@/store/useAppStore';

export function SecurityPage() {
  const activeProjectId = useAppStore((s) => s.activeProjectId);
  const addToast = useAppStore((s) => s.addToast);
  const queryClient = useQueryClient();

  const { data: secFindings = [] } = useQuery<Array<Record<string, any>>>({
    queryKey: ['security-findings', activeProjectId],
    enabled: Boolean(activeProjectId),
    queryFn: async () => (await api.get(`/security/${activeProjectId}/findings`)).data,
  });

  const { data: revFindings = [] } = useQuery<Array<Record<string, any>>>({
    queryKey: ['review-findings', activeProjectId],
    enabled: Boolean(activeProjectId),
    queryFn: async () => (await api.get(`/review/${activeProjectId}/findings`)).data,
  });

  const runScan = async () => {
    if (!activeProjectId) return;
    const res = await api.post(`/security/${activeProjectId}/scan`);
    await queryClient.invalidateQueries({ queryKey: ['security-findings', activeProjectId] });
    await queryClient.invalidateQueries({ queryKey: ['review-findings', activeProjectId] });
    addToast({
      type: 'info',
      title: 'Static & Secret Scan Complete',
      description: `${res.data.security_findings_added} security, ${res.data.review_findings_added} review findings`,
    });
  };

  const verifyFinding = async (id: string) => {
    await api.patch(`/quality/finding/${id}/verify`, null, { params: { status_value: 'verified' } });
    await queryClient.invalidateQueries({ queryKey: ['security-findings', activeProjectId] });
    await queryClient.invalidateQueries({ queryKey: ['review-findings', activeProjectId] });
  };

  if (!activeProjectId) return <div className="text-sm text-[#94A3B8]">Select a project first.</div>;

  const combined: Array<Record<string, any>> = [
    ...secFindings.map((f) => ({ ...f, kind: 'Security' })),
    ...revFindings.map((f) => ({ ...f, kind: 'Code Review' })),
  ];

  return (
    <div className="space-y-6 max-w-6xl mx-auto">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold flex items-center gap-2">
            <ShieldCheck className="h-6 w-6 text-[#8B5CF6]" /> Security & Code Review Center
          </h1>
          <p className="text-sm text-[#94A3B8]">
            Deterministic AST, secret, and dependency scanning separated from AI recommendations. Does not guarantee absence of vulnerabilities.
          </p>
        </div>
        <button
          onClick={runScan}
          className="rounded-lg bg-[#8B5CF6] px-4 py-2 text-xs font-semibold text-white"
        >
          Run Security & Quality Scan
        </button>
      </div>

      <div className="space-y-3">
        {combined.map((f) => (
          <div key={f.id} className="rounded-xl border border-white/10 bg-[#151A24] p-4 space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span
                  className={`rounded px-2 py-0.5 font-mono text-[10px] uppercase ${
                    f.severity === 'critical' || f.severity === 'high'
                      ? 'bg-[#EF4444]/20 text-[#FCA5A5]'
                      : 'bg-[#F59E0B]/20 text-[#FCD34D]'
                  }`}
                >
                  {f.severity}
                </span>
                <span className="rounded bg-[#06B6D4]/15 px-2 py-0.5 font-mono text-[10px] text-[#06B6D4]">
                  {f.source_type} · {f.kind}
                </span>
                <span className="font-semibold text-sm">{f.title}</span>
              </div>
              <button
                onClick={() => verifyFinding(f.id)}
                className="inline-flex items-center gap-1 rounded border border-white/10 px-2.5 py-1 text-xs text-[#94A3B8] hover:text-white"
              >
                <Check className="h-3 w-3" /> {f.verification_status}
              </button>
            </div>
            <div className="font-mono text-xs text-[#94A3B8]">
              {f.file_path}
              {f.line_number ? `:${f.line_number}` : ''}
            </div>
            {f.evidence && (
              <pre className="rounded bg-[#0E1118] p-2 font-mono text-xs text-[#E2E8F0] overflow-x-auto">
                {f.evidence}
              </pre>
            )}
            <p className="text-xs text-[#86EFAC]">Remediation: {f.remediation}</p>
          </div>
        ))}
        {combined.length === 0 && (
          <div className="rounded-xl border border-white/10 bg-[#151A24] p-8 text-center text-sm text-[#94A3B8]">
            No findings recorded yet. Click Run Security & Quality Scan to analyze the repository.
          </div>
        )}
      </div>
    </div>
  );
}
