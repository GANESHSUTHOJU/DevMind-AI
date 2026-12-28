import { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Brain, Plus, Trash2 } from 'lucide-react';
import { api, formatApiError } from '@/services/api';
import { useAppStore } from '@/store/useAppStore';

export function MemoryPage() {
  const activeProjectId = useAppStore((s) => s.activeProjectId);
  const addToast = useAppStore((s) => s.addToast);
  const queryClient = useQueryClient();

  const [memType, setMemType] = useState<'working' | 'episodic' | 'semantic' | 'procedural'>('procedural');
  const [title, setTitle] = useState('');
  const [content, setContent] = useState('');
  const [search, setSearch] = useState('');

  const { data: memories = [] } = useQuery<Array<Record<string, any>>>({
    queryKey: ['memories', activeProjectId, search],
    enabled: Boolean(activeProjectId),
    queryFn: async () => (await api.get(`/memory/${activeProjectId}`, { params: { q: search } })).data,
  });

  const { data: indexedDocs = [] } = useQuery<Array<Record<string, any>>>({
    queryKey: ['indexed-docs', activeProjectId],
    enabled: Boolean(activeProjectId),
    queryFn: async () => (await api.get(`/intelligence/${activeProjectId}/documents`)).data.documents,
  });

  const addMemory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeProjectId || !title.trim() || !content.trim()) return;
    try {
      await api.post('/memory', {
        project_id: activeProjectId,
        memory_type: memType,
        title,
        content,
      });
      setTitle('');
      setContent('');
      await queryClient.invalidateQueries({ queryKey: ['memories', activeProjectId] });
      addToast({ type: 'success', title: 'Memory saved (secret-redacted)' });
    } catch (err) {
      addToast({ type: 'error', title: 'Save memory failed', description: formatApiError(err) });
    }
  };

  const deleteMemory = async (id: string) => {
    await api.delete(`/memory/${id}`);
    await queryClient.invalidateQueries({ queryKey: ['memories', activeProjectId] });
  };

  if (!activeProjectId) return <div className="text-sm text-[#94A3B8]">Select a project first.</div>;

  return (
    <div className="space-y-6 max-w-6xl mx-auto">
      <div>
        <h1 className="text-2xl font-bold flex items-center gap-2">
          <Brain className="h-6 w-6 text-[#8B5CF6]" /> Memory & Knowledge Center
        </h1>
        <p className="text-sm text-[#94A3B8]">
          Working, Episodic, Semantic, and Procedural memory with automatic secret redaction and indexed RAG chunks.
        </p>
      </div>

      <form onSubmit={addMemory} className="rounded-xl border border-white/10 bg-[#151A24] p-4 space-y-3">
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <select
            value={memType}
            onChange={(e) => setMemType(e.target.value as any)}
            className="rounded-lg border border-white/10 bg-[#0E1118] px-3 py-2 text-xs text-[#F8FAFC]"
          >
            <option value="working">Working Memory</option>
            <option value="episodic">Episodic Memory</option>
            <option value="semantic">Semantic Memory</option>
            <option value="procedural">Procedural Memory</option>
          </select>
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Memory Title / Convention"
            className="sm:col-span-2 rounded-lg border border-white/10 bg-[#0E1118] px-3 py-2 text-xs text-[#F8FAFC]"
          />
        </div>
        <textarea
          rows={2}
          value={content}
          onChange={(e) => setContent(e.target.value)}
          placeholder="Store architectural decision, convention, or reusable procedure (secrets auto-redacted)..."
          className="w-full rounded-lg border border-white/10 bg-[#0E1118] p-2.5 text-xs text-[#F8FAFC]"
        />
        <button type="submit" className="inline-flex items-center gap-1.5 rounded-lg bg-[#8B5CF6] px-4 py-2 text-xs font-medium text-white">
          <Plus className="h-3.5 w-3.5" /> Add Memory Entry
        </button>
      </form>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="rounded-xl border border-white/10 bg-[#151A24] p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold">Project Memory ({memories.length})</h2>
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search memory..."
              className="rounded border border-white/10 bg-[#0E1118] px-2.5 py-1 text-xs text-[#F8FAFC]"
            />
          </div>
          <div className="space-y-2 max-h-96 overflow-y-auto">
            {memories.map((m) => (
              <div key={m.id} className="rounded-lg bg-[#0E1118] p-3 text-xs space-y-1">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-[#F8FAFC]">{m.title}</span>
                  <div className="flex items-center gap-2">
                    <span className="rounded bg-[#8B5CF6]/20 px-1.5 py-0.5 font-mono text-[10px] text-[#C4B5FD]">
                      {m.memory_type}
                    </span>
                    <button onClick={() => deleteMemory(m.id)} aria-label="Delete memory" className="text-[#EF4444]">
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
                <p className="text-[#94A3B8] whitespace-pre-wrap">{m.content}</p>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-white/10 bg-[#151A24] p-4 space-y-3">
          <h2 className="text-sm font-semibold">Indexed RAG Documents ({indexedDocs.length})</h2>
          <div className="space-y-2 max-h-96 overflow-y-auto">
            {indexedDocs.map((d) => (
              <div key={d.id} className="rounded-lg bg-[#0E1118] p-3 text-xs">
                <div className="font-mono text-[#06B6D4]">{d.source_path} (chunk #{d.chunk_index})</div>
                <div className="mt-1 text-[11px] text-[#94A3B8]">
                  Model: {d.embedding_model} · Symbols: {(d.symbols || []).slice(0, 6).join(', ')}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
