import { useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Background, Controls, ReactFlow, type Edge, type Node } from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { Bot } from 'lucide-react';
import { api } from '@/services/api';
import { useAppStore } from '@/store/useAppStore';
import { LivePulseDot, StaggerGrid, StaggerItem } from '@/components/MotionPrimitives';
import type { AgentProfile } from '@/types/api';

export function AgentsPage() {
  const activeProjectId = useAppStore((s) => s.activeProjectId);
  const theme = useAppStore((s) => s.theme);

  const { data: profiles = [] } = useQuery<AgentProfile[]>({
    queryKey: ['agent-profiles'],
    queryFn: async () => (await api.get('/agents/profiles')).data.agents,
  });

  const { data: executions = [] } = useQuery<Array<Record<string, any>>>({
    queryKey: ['agent-executions', activeProjectId],
    enabled: Boolean(activeProjectId),
    queryFn: async () => (await api.get(`/agents/executions/${activeProjectId}`)).data.executions,
  });

  const latestByAgent = useMemo(() => {
    const map: Record<string, any> = {};
    for (const ex of executions) {
      if (!map[ex.agent_id]) map[ex.agent_id] = ex;
    }
    return map;
  }, [executions]);

  const { nodes, edges } = useMemo(() => {
    const tierY: Record<string, number> = { management: 20, engineering: 170, quality: 320, delivery: 470 };
    const tierCount: Record<string, number> = { management: 0, engineering: 0, quality: 0, delivery: 0 };

    const rfNodes: Node[] = profiles.map((p) => {
      const idx = tierCount[p.tier] ?? 0;
      tierCount[p.tier] = idx + 1;
      const ex = latestByAgent[p.agent_id];
      const status = ex?.status || 'idle';
      return {
        id: p.agent_id,
        position: { x: 40 + idx * 210, y: tierY[p.tier] ?? 20 },
        data: { label: `${p.name}\n[${status}]` },
        style: {
          background: theme === 'dark' ? '#191F2B' : '#FFFFFF',
          color: theme === 'dark' ? '#F8FAFC' : '#0F172A',
          border: status === 'completed' ? '1px solid #22C55E' : status === 'failed' ? '1px solid #EF4444' : '1px solid #8B5CF6',
          borderRadius: 8,
          fontSize: 11,
          padding: 8,
          width: 180,
          whiteSpace: 'pre-line',
        },
      };
    });

    const rfEdges: Edge[] = [
      { id: 'e1', source: 'supervisor', target: 'requirement_analyst', animated: true },
      { id: 'e2', source: 'requirement_analyst', target: 'planner' },
      { id: 'e3', source: 'planner', target: 'architect' },
      { id: 'e4', source: 'architect', target: 'backend_engineer' },
      { id: 'e5', source: 'architect', target: 'frontend_engineer' },
      { id: 'e6', source: 'backend_engineer', target: 'tester' },
      { id: 'e7', source: 'tester', target: 'debugger' },
      { id: 'e8', source: 'backend_engineer', target: 'security_auditor' },
      { id: 'e9', source: 'security_auditor', target: 'code_reviewer' },
      { id: 'e10', source: 'code_reviewer', target: 'documenter' },
      { id: 'e11', source: 'code_intelligence', target: 'knowledge_manager' },
    ];
    return { nodes: rfNodes, edges: rfEdges };
  }, [profiles, latestByAgent, theme]);

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">Agent Command Center</h1>
          <p className="text-sm text-[#94A3B8]">
            All 18 specialized agent roles, permission boundaries, real execution metrics, and LangGraph orchestration topology.
          </p>
        </div>
        <div className="flex flex-wrap gap-2 text-[11px] font-mono">
          {[
            { label: 'Management', count: profiles.filter((p) => p.tier === 'management').length, color: '#8B5CF6' },
            { label: 'Engineering', count: profiles.filter((p) => p.tier === 'engineering').length, color: '#06B6D4' },
            { label: 'Quality', count: profiles.filter((p) => p.tier === 'quality').length, color: '#22C55E' },
            { label: 'Delivery', count: profiles.filter((p) => p.tier === 'delivery').length, color: '#F59E0B' },
          ].map((t) => (
            <span
              key={t.label}
              className="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-[#151A24] px-3 py-1"
            >
              <LivePulseDot active={false} color={t.color} />
              {t.label}: {t.count}
            </span>
          ))}
        </div>
      </div>

      {/* React Flow Topology */}
      <div className="h-[420px] rounded-2xl border border-white/10 bg-[#0E1118] overflow-hidden shadow-sm">
        <ReactFlow nodes={nodes} edges={edges} fitView fitViewOptions={{ padding: 0.25 }}>
          <Background color={theme === 'dark' ? '#1E293B' : '#CBD5E1'} gap={20} />
          <Controls position="top-right" />
        </ReactFlow>
      </div>

      {/* Agent Roster */}
      <StaggerGrid className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {profiles.map((p) => {
          const ex = latestByAgent[p.agent_id];
          const isWorking = ex?.status === 'working';
          return (
            <StaggerItem key={p.agent_id} className="rounded-xl border border-white/10 bg-[#151A24] p-4 space-y-2 card-elevated">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 font-semibold text-sm">
                  <Bot className="h-4 w-4 text-[#8B5CF6]" />
                  {p.name}
                </div>
                <span className="inline-flex items-center gap-1.5 rounded bg-[#191F2B] px-2 py-0.5 font-mono text-[10px] text-[#06B6D4]">
                  {isWorking && <LivePulseDot color="#22C55E" />}
                  {ex?.status || 'idle'}
                </span>
              </div>
              <p className="text-xs text-[#94A3B8]">{p.role_summary}</p>
              <div className="flex flex-wrap gap-1 pt-1">
                {p.allowed_tools.map((t) => (
                  <span key={t} className="rounded bg-[#0E1118] px-1.5 py-0.5 font-mono text-[10px] text-[#94A3B8]">
                    {t}
                  </span>
                ))}
              </div>
              {ex && (
                <div className="border-t border-white/10 pt-2 text-[11px] font-mono text-[#94A3B8]">
                  Duration: {ex.duration_ms}ms · Tokens: {ex.prompt_tokens + ex.completion_tokens} · Retries: {ex.retry_count}
                </div>
              )}
            </StaggerItem>
          );
        })}
      </StaggerGrid>
    </div>
  );
}
