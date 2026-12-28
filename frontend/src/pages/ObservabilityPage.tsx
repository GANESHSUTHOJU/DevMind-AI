import { useQuery } from '@tanstack/react-query';
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Activity } from 'lucide-react';
import { api } from '@/services/api';
import { useAppStore } from '@/store/useAppStore';
import { StaggerGrid, StaggerItem } from '@/components/MotionPrimitives';

export function ObservabilityPage() {
  const theme = useAppStore((s) => s.theme);
  const { data: metrics } = useQuery({
    queryKey: ['obs-metrics'],
    queryFn: async () => (await api.get('/observability/metrics')).data,
  });

  const { data: traces = [] } = useQuery<Array<Record<string, any>>>({
    queryKey: ['obs-traces'],
    queryFn: async () => (await api.get('/observability/traces')).data.traces,
  });

  return (
    <div className="space-y-6 max-w-6xl mx-auto">
      <div>
        <h1 className="text-2xl font-bold flex items-center gap-2">
          <Activity className="h-6 w-6 text-[#06B6D4]" /> AI Observability Center
        </h1>
        <p className="text-sm text-[#94A3B8]">
          Real telemetry derived exclusively from persisted LLM usage, agent executions, and OpenTelemetry spans.
        </p>
      </div>

      {metrics && (
        <StaggerGrid className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <StaggerItem className="rounded-xl border border-white/10 bg-[#151A24] p-4 card-elevated">
            <div className="text-xs text-[#94A3B8]">LLM Requests</div>
            <div className="mt-1 text-xl font-mono tabular-nums font-semibold">{metrics.llm_request_count}</div>
          </StaggerItem>
          <StaggerItem className="rounded-xl border border-white/10 bg-[#151A24] p-4 card-elevated">
            <div className="text-xs text-[#94A3B8]">Total Tokens</div>
            <div className="mt-1 text-xl font-mono tabular-nums font-semibold">{metrics.total_tokens.toLocaleString()}</div>
          </StaggerItem>
          <StaggerItem className="rounded-xl border border-white/10 bg-[#151A24] p-4 card-elevated">
            <div className="text-xs text-[#94A3B8]">Avg LLM Latency</div>
            <div className="mt-1 text-xl font-mono tabular-nums font-semibold">{metrics.avg_llm_latency_ms} ms</div>
          </StaggerItem>
          <StaggerItem className="rounded-xl border border-white/10 bg-[#151A24] p-4 card-elevated">
            <div className="text-xs text-[#94A3B8]">Workflow Success Rate</div>
            <div className="mt-1 text-xl font-mono tabular-nums font-semibold">{metrics.workflow_success_rate}%</div>
          </StaggerItem>
        </StaggerGrid>
      )}

      <div className="rounded-xl border border-white/10 bg-[#151A24] p-5">
        <h2 className="text-sm font-semibold mb-4">Token Usage by Provider</h2>
        {metrics?.provider_breakdown?.length > 0 ? (
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={metrics.provider_breakdown}>
                <XAxis dataKey="provider" stroke="#94A3B8" fontSize={12} />
                <YAxis stroke="#94A3B8" fontSize={12} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: theme === 'dark' ? '#0E1118' : '#FFFFFF',
                    borderColor: theme === 'dark' ? '#334155' : '#E2E8F0',
                    color: theme === 'dark' ? '#F8FAFC' : '#0F172A',
                    borderRadius: '10px',
                    fontSize: '12px',
                  }}
                />
                <Bar dataKey="tokens" fill="#8B5CF6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <div className="py-12 text-center text-xs text-[#94A3B8]">
            No LLM telemetry recorded yet. Run an AI workflow to populate provider metrics.
          </div>
        )}
      </div>

      <div className="rounded-xl border border-white/10 bg-[#151A24] p-5">
        <h2 className="text-sm font-semibold mb-3">Recent Agent Execution Traces</h2>
        <div className="space-y-2">
          {traces.map((t) => (
            <div key={t.id} className="flex flex-wrap items-center justify-between rounded bg-[#0E1118] px-3 py-2 text-xs font-mono">
              <span className="text-[#06B6D4]">{t.agent_id}</span>
              <span>{t.provider || 'local'} / {t.model || 'n/a'}</span>
              <span>{t.duration_ms}ms · {t.tokens} tok</span>
              <span className={t.status === 'completed' ? 'text-[#22C55E]' : 'text-[#EF4444]'}>{t.status}</span>
            </div>
          ))}
          {traces.length === 0 && <div className="text-xs text-[#94A3B8]">No execution traces yet.</div>}
        </div>
      </div>
    </div>
  );
}
