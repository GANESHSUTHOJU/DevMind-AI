import { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Network, RefreshCw, Search } from 'lucide-react';
import { api } from '@/services/api';
import { useAppStore } from '@/store/useAppStore';

export function IntelligencePage() {
  const activeProjectId = useAppStore((s) => s.activeProjectId);
  const addToast = useAppStore((s) => s.addToast);
  const queryClient = useQueryClient();
  const [query, setQuery] = useState('');
  const [strategy, setStrategy] = useState<'adaptive' | 'hybrid' | 'semantic' | 'keyword' | 'graph'>('adaptive');
  const [hits, setHits] = useState<Array<Record<string, any>>>([]);

  const { data: graph } = useQuery({
    queryKey: ['repo-graph', activeProjectId],
    enabled: Boolean(activeProjectId),
    queryFn: async () => (await api.get(`/intelligence/${activeProjectId}/graph`)).data,
  });

  const reindex = async () => {
    if (!activeProjectId) return;
    const res = await api.post(`/intelligence/${activeProjectId}/index`);
    await queryClient.invalidateQueries({ queryKey: ['repo-graph', activeProjectId] });
    addToast({
      type: 'success',
      title: 'Incremental index complete',
      description: `${res.data.updated_files} updated, ${res.data.total_chunks} chunks`,
    });
  };

  const runSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeProjectId || !query.trim()) return;
    const res = await api.post('/intelligence/retrieve', {
      project_id: activeProjectId,
      query,
      strategy,
    });
    setHits(res.data.hits);
  };

  if (!activeProjectId) return <div className="text-sm text-[#94A3B8]">Select a project first.</div>;

  return (
    <div className="space-y-6 max-w-6xl mx-auto">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold flex items-center gap-2">
            <Network className="h-6 w-6 text-[#06B6D4]" /> Repository Intelligence
          </h1>
          <p className="text-sm text-[#94A3B8]">
            AST symbol extraction, dependency graph, duplicate detection, and Hybrid/Adaptive/Corrective RAG.
          </p>
        </div>
        <button
          onClick={reindex}
          className="inline-flex items-center gap-2 rounded-lg bg-[#8B5CF6] px-4 py-2 text-xs font-semibold text-white"
        >
          <RefreshCw className="h-3.5 w-3.5" /> Incremental Re-Index
        </button>
      </div>

      {graph && (
        <div className="grid grid-cols-2 sm:grid-cols-6 gap-3">
          {Object.entries(graph.summary).map(([k, v]) => (
            <div key={k} className="rounded-xl border border-white/10 bg-[#151A24] p-3">
              <div className="text-[11px] text-[#94A3B8]">{k.replace(/_/g, ' ')}</div>
              <div className="mt-1 text-lg font-mono font-semibold">{String(v)}</div>
            </div>
          ))}
        </div>
      )}

      <form onSubmit={runSearch} className="flex flex-wrap gap-2 rounded-xl border border-white/10 bg-[#151A24] p-4">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="h-4 w-4 text-[#94A3B8] absolute left-3 top-2.5" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Semantic / symbol / dependency search..."
            className="w-full rounded-lg border border-white/10 bg-[#0E1118] pl-9 pr-3 py-2 text-sm text-[#F8FAFC]"
          />
        </div>
        <select
          value={strategy}
          onChange={(e) => setStrategy(e.target.value as any)}
          className="rounded-lg border border-white/10 bg-[#0E1118] px-3 py-2 text-xs text-[#F8FAFC]"
        >
          <option value="adaptive">Adaptive RAG</option>
          <option value="hybrid">Hybrid (Vector + BM25)</option>
          <option value="semantic">Semantic Vector</option>
          <option value="keyword">BM25 Keyword</option>
          <option value="graph">Graph-Assisted</option>
        </select>
        <button type="submit" className="rounded-lg bg-[#06B6D4] px-4 py-2 text-xs font-semibold text-black">
          Retrieve Evidence
        </button>
      </form>

      {hits.length > 0 && (
        <div className="space-y-3">
          {hits.map((h) => (
            <div key={h.document_id} className="rounded-xl border border-white/10 bg-[#151A24] p-4">
              <div className="flex items-center justify-between text-xs font-mono mb-2">
                <span className="text-[#06B6D4]">{h.source_path}</span>
                <span className="text-[#94A3B8]">Score: {h.score} · {h.retrieval_method}</span>
              </div>
              <pre className="rounded bg-[#0E1118] p-3 font-mono text-xs text-[#E2E8F0] overflow-x-auto">
                {h.content}
              </pre>
            </div>
          ))}
        </div>
      )}

      {graph?.nodes && (
        <div className="rounded-xl border border-white/10 bg-[#151A24] p-4">
          <h2 className="text-sm font-semibold mb-3">Extracted Modules & Symbols</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {graph.nodes.map((n: any) => (
              <div key={n.id} className="rounded-lg border border-white/5 bg-[#0E1118] p-3 text-xs">
                <div className="font-mono text-[#F8FAFC]">{n.id}</div>
                <div className="text-[#94A3B8] mt-1">
                  Symbols: {n.symbols.slice(0, 8).join(', ') || 'none'}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
