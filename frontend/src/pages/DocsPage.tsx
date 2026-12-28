import { useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { useQuery } from '@tanstack/react-query';
import { BookOpen, Download } from 'lucide-react';
import { api, formatApiError } from '@/services/api';
import { useAppStore } from '@/store/useAppStore';

export function DocsPage() {
  const activeProjectId = useAppStore((s) => s.activeProjectId);
  const addToast = useAppStore((s) => s.addToast);
  const theme = useAppStore((s) => s.theme);
  const [markdown, setMarkdown] = useState('# Documentation Studio\n\nGenerate or edit project documentation.');
  const [docPath, setDocPath] = useState('README.md');

  const { data: adrs = [] } = useQuery<Array<Record<string, any>>>({
    queryKey: ['adrs', activeProjectId],
    enabled: Boolean(activeProjectId),
    queryFn: async () => (await api.get(`/docs/${activeProjectId}/adrs`)).data.adrs,
  });

  const generateDoc = async (kind: 'readme' | 'api' | 'architecture' | 'changelog' | 'deployment') => {
    if (!activeProjectId) return;
    try {
      const res = await api.post(`/docs/${activeProjectId}/generate`, null, { params: { doc_kind: kind } });
      setDocPath(res.data.path);
      setMarkdown(res.data.content);
      addToast({ type: 'success', title: `Generated ${res.data.path}` });
    } catch (err) {
      addToast({ type: 'error', title: 'Doc generation failed', description: formatApiError(err) });
    }
  };

  const downloadMd = () => {
    const blob = new Blob([markdown], { type: 'text/markdown' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = docPath.split('/').pop() || 'DOCUMENTATION.md';
    a.click();
    URL.revokeObjectURL(url);
  };

  if (!activeProjectId) return <div className="text-sm text-[#94A3B8]">Select a project first.</div>;

  return (
    <div className="space-y-6 max-w-6xl mx-auto">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold flex items-center gap-2">
            <BookOpen className="h-6 w-6 text-[#06B6D4]" /> Documentation Studio
          </h1>
          <p className="text-sm text-[#94A3B8]">
            Generate code-grounded README, API specs, Architecture docs, Changelogs, and ADRs.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {(['readme', 'api', 'architecture', 'deployment', 'changelog'] as const).map((k) => (
            <button
              key={k}
              onClick={() => generateDoc(k)}
              className="rounded-lg border border-white/10 bg-[#151A24] px-3 py-1.5 text-xs capitalize hover:border-[#8B5CF6]"
            >
              Generate {k}
            </button>
          ))}
          <button
            onClick={downloadMd}
            className="inline-flex items-center gap-1 rounded-lg bg-[#8B5CF6] px-3 py-1.5 text-xs font-medium text-white"
          >
            <Download className="h-3.5 w-3.5" /> Download
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <textarea
          rows={18}
          value={markdown}
          onChange={(e) => setMarkdown(e.target.value)}
          className="rounded-xl border border-white/10 bg-[#0E1118] p-4 font-mono text-xs text-[#F8FAFC]"
        />
        <div className={`rounded-xl border border-white/10 bg-[#151A24] p-5 prose ${theme === 'dark' ? 'prose-invert' : ''} prose-sm max-w-none overflow-y-auto max-h-[430px]`}>
          <ReactMarkdown remarkPlugins={[remarkGfm]}>{markdown}</ReactMarkdown>
        </div>
      </div>

      {adrs.length > 0 && (
        <div className="rounded-xl border border-white/10 bg-[#151A24] p-4 space-y-2">
          <h2 className="text-sm font-semibold">Architecture Decision Records (ADRs)</h2>
          {adrs.map((adr) => (
            <div key={adr.id} className="rounded-lg bg-[#0E1118] p-3 text-xs">
              <div className="font-semibold text-[#F8FAFC]">
                ADR-{adr.adr_number}: {adr.title}
              </div>
              <div className="mt-1 text-[#94A3B8]">{adr.decision}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
