import { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Play, TestTube2, Wrench } from 'lucide-react';
import { api } from '@/services/api';
import { useAppStore } from '@/store/useAppStore';

export function TestingPage() {
  const activeProjectId = useAppStore((s) => s.activeProjectId);
  const addToast = useAppStore((s) => s.addToast);
  const queryClient = useQueryClient();
  const [suiteType, setSuiteType] = useState<'unit' | 'integration' | 'e2e' | 'all'>('unit');
  const [autoHeal, setAutoHeal] = useState(true);
  const [running, setRunning] = useState(false);

  const { data: runs = [] } = useQuery<Array<Record<string, any>>>({
    queryKey: ['test-runs', activeProjectId],
    enabled: Boolean(activeProjectId),
    queryFn: async () => (await api.get(`/testing/${activeProjectId}`)).data,
  });

  const handleRun = async () => {
    if (!activeProjectId) return;
    setRunning(true);
    try {
      const res = await api.post('/testing/run', {
        project_id: activeProjectId,
        suite_type: suiteType,
        auto_heal: autoHeal,
        max_repair_attempts: 3,
      });
      await queryClient.invalidateQueries({ queryKey: ['test-runs', activeProjectId] });
      addToast({ type: 'info', title: `Test run: ${res.data.status}` });
    } finally {
      setRunning(false);
    }
  };

  if (!activeProjectId) return <div className="text-sm text-[#94A3B8]">Select a project first.</div>;

  return (
    <div className="space-y-6 max-w-6xl mx-auto">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold flex items-center gap-2">
            <TestTube2 className="h-6 w-6 text-[#22C55E]" /> Testing & Self-Healing Center
          </h1>
          <p className="text-sm text-[#94A3B8]">
            Isolated test execution, coverage telemetry, and bounded 3-attempt automatic repair without weakening assertions.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select
            value={suiteType}
            onChange={(e) => setSuiteType(e.target.value as any)}
            className="rounded-lg border border-white/10 bg-[#151A24] px-3 py-2 text-xs text-[#F8FAFC]"
          >
            <option value="unit">Unit Suite</option>
            <option value="integration">Integration Suite</option>
            <option value="e2e">End-to-End Suite</option>
            <option value="all">All Suites</option>
          </select>
          <label className="flex items-center gap-1.5 text-xs text-[#94A3B8]">
            <input type="checkbox" checked={autoHeal} onChange={(e) => setAutoHeal(e.target.checked)} />
            Auto-Heal (max 3)
          </label>
          <button
            onClick={handleRun}
            disabled={running}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#22C55E] px-4 py-2 text-xs font-semibold text-black disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" /> {running ? 'Running...' : 'Run Tests'}
          </button>
        </div>
      </div>

      <div className="space-y-4">
        {runs.map((run) => (
          <div key={run.id} className="rounded-xl border border-white/10 bg-[#151A24] p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-3">
                <span className="font-mono text-xs uppercase text-[#06B6D4]">{run.suite_type}</span>
                <span className="rounded bg-[#0E1118] px-2.5 py-0.5 font-mono text-xs">
                  Status: {run.status}
                </span>
              </div>
              <div className="font-mono text-xs text-[#94A3B8]">
                Passed: {run.passed_tests}/{run.total_tests} · Coverage: {run.coverage_percent}% · Repairs: {run.repair_attempts}
              </div>
            </div>
            <pre className="rounded bg-[#0E1118] p-3 font-mono text-xs text-[#E2E8F0] whitespace-pre-wrap">
              {run.raw_output}
            </pre>
            {run.repair_history_json?.length > 0 && (
              <div className="rounded-lg border border-[#F59E0B]/30 bg-[#F59E0B]/10 p-3 text-xs space-y-1">
                <div className="font-semibold flex items-center gap-1.5 text-[#FCD34D]">
                  <Wrench className="h-3.5 w-3.5" /> Self-Healing Attempt Log
                </div>
                {run.repair_history_json.map((rh: any, idx: number) => (
                  <div key={idx} className="font-mono text-[#E2E8F0]">
                    Attempt #{rh.attempt}: {rh.failure} (repaired={String(rh.repaired)})
                  </div>
                ))}
              </div>
            )}
          </div>
        ))}
        {runs.length === 0 && (
          <div className="rounded-xl border border-white/10 bg-[#151A24] p-8 text-center text-sm text-[#94A3B8]">
            No test runs recorded yet. Click Run Tests to execute diagnostics.
          </div>
        )}
      </div>
    </div>
  );
}
