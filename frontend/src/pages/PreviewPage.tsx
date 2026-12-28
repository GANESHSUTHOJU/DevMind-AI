import { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, RefreshCw, ShieldAlert } from 'lucide-react';
import { api, formatApiError } from '@/services/api';

export function PreviewPage() {
  const { projectId } = useParams<{ projectId: string }>();
  const [html, setHtml] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [nonce, setNonce] = useState(0);

  const loadPreview = useCallback(async () => {
    if (!projectId) {
      setError('Missing project ID.');
      setLoading(false);
      return;
    }
    setLoading(true);
    setError('');
    try {
      const res = await api.get(`/execution/preview/${projectId}`, { responseType: 'text' });
      setHtml(typeof res.data === 'string' ? res.data : String(res.data || ''));
    } catch (err) {
      setError(formatApiError(err, 'Unable to load Live Server preview.'));
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    void loadPreview();
  }, [loadPreview, nonce]);

  return (
    <div className="flex h-screen w-screen flex-col bg-[#090B10] text-[#F8FAFC]">
      <header className="flex h-10 shrink-0 items-center justify-between border-b border-white/10 bg-[#0E1118] px-4 text-xs">
        <div className="flex items-center gap-3">
          <Link
            to={projectId ? `/workspace/${projectId}` : '/workspace'}
            className="inline-flex items-center gap-1.5 rounded-md border border-white/10 bg-[#151A24] px-2.5 py-1 text-[#94A3B8] hover:text-[#F8FAFC]"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> Back to IDE
          </Link>
          <span className="font-mono text-[#06B6D4]">
            DevMind Live Server · Full-Page Sandboxed Preview
          </span>
        </div>
        <button
          type="button"
          onClick={() => setNonce((n) => n + 1)}
          className="inline-flex items-center gap-1.5 rounded-md border border-white/10 bg-[#151A24] px-2.5 py-1 text-[#F8FAFC] hover:border-[#8B5CF6]/50"
        >
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </button>
      </header>

      <main className="relative flex-1 min-h-0 bg-white">
        {loading && (
          <div className="absolute inset-0 z-10 flex items-center justify-center bg-[#090B10]/80 text-xs font-mono text-[#06B6D4]">
            Starting full-page Live Server preview...
          </div>
        )}
        {error ? (
          <div className="flex h-full items-center justify-center bg-[#090B10] p-6">
            <div className="max-w-md rounded-xl border border-[#EF4444]/40 bg-[#151A24] p-5 text-xs space-y-3">
              <div className="flex items-center gap-2 font-semibold text-[#FCA5A5]">
                <ShieldAlert className="h-4 w-4" /> Live Server Preview Unavailable
              </div>
              <p className="font-mono text-[#94A3B8]">{error}</p>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => setNonce((n) => n + 1)}
                  className="rounded-lg bg-[#8B5CF6] px-3 py-1.5 font-medium text-white"
                >
                  Retry
                </button>
                <Link
                  to="/auth"
                  className="rounded-lg border border-white/10 px-3 py-1.5 text-[#06B6D4]"
                >
                  Sign In
                </Link>
              </div>
            </div>
          </div>
        ) : (
          <iframe
            key={nonce}
            title="Full-Page Live Server Preview"
            sandbox="allow-scripts"
            srcDoc={html}
            className="h-full w-full border-0 bg-white"
          />
        )}
      </main>
    </div>
  );
}
