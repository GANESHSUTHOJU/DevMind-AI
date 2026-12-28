import { useEffect, useState } from 'react';
import { CheckCircle2, KeyRound, Save, Settings as SettingsIcon, Shield, Sliders } from 'lucide-react';
import { api, formatApiError } from '@/services/api';
import { useAppStore } from '@/store/useAppStore';

export function SettingsPage() {
  const { addToast, executionMode, setExecutionMode, theme, setTheme } = useAppStore();
  const [form, setForm] = useState({
    execution_mode: executionMode,
    autonomy_mode: 'collaborative',
    preferred_provider: 'gemini',
    preferred_model: '',
    ollama_base_url: 'http://localhost:11434',
    max_tokens_per_workflow: 250000,
    max_cost_usd_per_workflow: 5.0,
    max_repair_attempts: 3,
    data_retention_days: 90,
    gemini_api_key: '',
    openai_api_key: '',
    anthropic_api_key: '',
    groq_api_key: '',
    openrouter_api_key: '',
  });
  const [statusFlags, setStatusFlags] = useState({
    has_gemini_key: false,
    has_openai_key: false,
    has_anthropic_key: false,
    has_groq_key: false,
    has_openrouter_key: false,
  });
  const [testResults, setTestResults] = useState<Record<string, { ok: boolean; detail: string }>>({});
  const [testingProvider, setTestingProvider] = useState<string | null>(null);

  const testProviderConnection = async (provider: string) => {
    setTestingProvider(provider);
    try {
      const res = await api.post('/llm/test-provider', null, { params: { provider } });
      setTestResults((prev) => ({
        ...prev,
        [provider]: {
          ok: Boolean(res.data.ok),
          detail: res.data.ok ? `${res.data.model} (${res.data.latency_ms}ms)` : res.data.detail,
        },
      }));
    } catch (err) {
      setTestResults((prev) => ({
        ...prev,
        [provider]: { ok: false, detail: formatApiError(err) },
      }));
    } finally {
      setTestingProvider(null);
    }
  };

  useEffect(() => {
    api
      .get('/settings')
      .then((r) => {
        setForm((prev) => ({
          ...prev,
          execution_mode: r.data.execution_mode,
          autonomy_mode: r.data.autonomy_mode,
          preferred_provider: r.data.preferred_provider,
          preferred_model: r.data.preferred_model,
          ollama_base_url: r.data.ollama_base_url,
          max_tokens_per_workflow: r.data.max_tokens_per_workflow,
          max_cost_usd_per_workflow: r.data.max_cost_usd_per_workflow,
          max_repair_attempts: r.data.max_repair_attempts,
          data_retention_days: r.data.data_retention_days,
        }));
        setStatusFlags({
          has_gemini_key: r.data.has_gemini_key,
          has_openai_key: r.data.has_openai_key,
          has_anthropic_key: r.data.has_anthropic_key,
          has_groq_key: Boolean(r.data.has_groq_key),
          has_openrouter_key: Boolean(r.data.has_openrouter_key),
        });
      })
      .catch(() => {
        // keep defaults
      });
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    const payload: Record<string, unknown> = {
      execution_mode: form.execution_mode,
      autonomy_mode: form.autonomy_mode,
      preferred_provider: form.preferred_provider,
      preferred_model: form.preferred_model,
      ollama_base_url: form.ollama_base_url,
      max_tokens_per_workflow: Number(form.max_tokens_per_workflow),
      max_cost_usd_per_workflow: Number(form.max_cost_usd_per_workflow),
      max_repair_attempts: Number(form.max_repair_attempts),
      data_retention_days: Number(form.data_retention_days),
    };
    if (form.gemini_api_key) payload.gemini_api_key = form.gemini_api_key;
    if (form.openai_api_key) payload.openai_api_key = form.openai_api_key;
    if (form.anthropic_api_key) payload.anthropic_api_key = form.anthropic_api_key;
    if (form.groq_api_key) payload.groq_api_key = form.groq_api_key;
    if (form.openrouter_api_key) payload.openrouter_api_key = form.openrouter_api_key;

    try {
      const res = await api.patch('/settings', { ...payload, theme });
      setExecutionMode(res.data.execution_mode);
      setTheme(res.data.theme);
      setStatusFlags({
        has_gemini_key: res.data.has_gemini_key,
        has_openai_key: res.data.has_openai_key,
        has_anthropic_key: res.data.has_anthropic_key,
        has_groq_key: Boolean(res.data.has_groq_key),
        has_openrouter_key: Boolean(res.data.has_openrouter_key),
      });
      setForm((prev) => ({
        ...prev,
        gemini_api_key: '',
        openai_api_key: '',
        anthropic_api_key: '',
        groq_api_key: '',
        openrouter_api_key: '',
      }));
      addToast({ type: 'success', title: 'Settings encrypted & saved' });
    } catch (err) {
      addToast({ type: 'error', title: 'Save settings failed', description: formatApiError(err) });
    }
  };

  const providers = [
    { key: 'gemini', label: 'Google Gemini', badge: 'Free Tier / Fast', configured: statusFlags.has_gemini_key, field: 'gemini_api_key' as const, placeholder: 'AIza...' },
    { key: 'groq', label: 'Groq Cloud', badge: 'Free Tier / Ultra-Fast', configured: statusFlags.has_groq_key, field: 'groq_api_key' as const, placeholder: 'gsk_...' },
    { key: 'openrouter', label: 'OpenRouter', badge: ':free Models', configured: statusFlags.has_openrouter_key, field: 'openrouter_api_key' as const, placeholder: 'sk-or-...' },
    { key: 'openai', label: 'OpenAI', badge: 'Cloud', configured: statusFlags.has_openai_key, field: 'openai_api_key' as const, placeholder: 'sk-...' },
    { key: 'anthropic', label: 'Anthropic Claude', badge: 'Deep Reasoning', configured: statusFlags.has_anthropic_key, field: 'anthropic_api_key' as const, placeholder: 'sk-ant-...' },
  ];

  return (
    <div className="space-y-6 max-w-5xl mx-auto">
      <div className="rounded-2xl border border-white/10 bg-[#151A24] p-6 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold flex items-center gap-2.5">
            <SettingsIcon className="h-6 w-6 text-[#8B5CF6]" /> Settings & AI Provider Gateway
          </h1>
          <p className="mt-1 text-sm text-[#94A3B8]">
            Provider keys are encrypted at rest with Fernet and never returned in API responses or logs.
          </p>
        </div>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-[#22C55E]/30 bg-[#22C55E]/10 px-3 py-1 text-xs font-mono text-[#86EFAC]">
          <Shield className="h-3.5 w-3.5" /> Encrypted Vault Active
        </span>
      </div>

      <form onSubmit={handleSave} className="space-y-6">
        {/* Routing & Autonomy */}
        <div className="rounded-2xl border border-white/10 bg-[#151A24] p-6 space-y-4">
          <h2 className="text-sm font-semibold flex items-center gap-2">
            <Sliders className="h-4 w-4 text-[#06B6D4]" /> Routing & Autonomy Policy
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs text-[#94A3B8] mb-1.5">Default Execution Mode</label>
              <select
                value={form.execution_mode}
                onChange={(e) => setForm({ ...form, execution_mode: e.target.value as any })}
                className="w-full rounded-xl border border-white/10 bg-[#0E1118] px-3.5 py-2.5 text-sm text-[#F8FAFC]"
              >
                <option value="fast">Fast Mode</option>
                <option value="balanced">Balanced Mode</option>
                <option value="deep">Deep Engineering Mode</option>
                <option value="local">Local Mode (Ollama only)</option>
                <option value="custom">Custom Mode</option>
              </select>
            </div>
            <div>
              <label className="block text-xs text-[#94A3B8] mb-1.5">Autonomy Policy</label>
              <select
                value={form.autonomy_mode}
                onChange={(e) => setForm({ ...form, autonomy_mode: e.target.value })}
                className="w-full rounded-xl border border-white/10 bg-[#0E1118] px-3.5 py-2.5 text-sm text-[#F8FAFC]"
              >
                <option value="assist">Assist Mode</option>
                <option value="collaborative">Collaborative Mode</option>
                <option value="autonomous">Autonomous Mode</option>
              </select>
            </div>
          </div>
        </div>

        {/* Provider Key Vault Cards */}
        <div className="rounded-2xl border border-white/10 bg-[#151A24] p-6 space-y-4">
          <h2 className="text-sm font-semibold flex items-center gap-2">
            <KeyRound className="h-4 w-4 text-[#8B5CF6]" /> AI Provider Credentials
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {providers.map((p) => {
              const res = testResults[p.key];
              return (
                <div key={p.key} className="rounded-xl border border-white/10 bg-[#0E1118] p-4 space-y-2.5 card-elevated">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-sm text-[#F8FAFC]">{p.label}</span>
                      <span className="rounded-full bg-[#8B5CF6]/15 px-2 py-0.5 font-mono text-[10px] text-[#C4B5FD]">
                        {p.badge}
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      <span
                        className={`inline-flex items-center gap-1 text-[10px] font-mono ${
                          p.configured ? 'text-[#22C55E]' : 'text-[#94A3B8]'
                        }`}
                      >
                        {p.configured && <CheckCircle2 className="h-3 w-3" />}
                        {p.configured ? 'Configured' : 'Not set'}
                      </span>
                      <button
                        type="button"
                        onClick={() => void testProviderConnection(p.key)}
                        disabled={testingProvider === p.key}
                        className="rounded-lg border border-white/10 bg-[#151A24] px-2.5 py-1 text-[11px] font-medium text-[#06B6D4] hover:border-[#06B6D4]/50"
                      >
                        {testingProvider === p.key ? 'Testing...' : 'Test'}
                      </button>
                    </div>
                  </div>
                  <input
                    type="password"
                    value={form[p.field]}
                    onChange={(e) => setForm({ ...form, [p.field]: e.target.value })}
                    placeholder={p.configured ? '•••••••••••• (leave blank to keep)' : p.placeholder}
                    className="w-full rounded-lg border border-white/10 bg-[#151A24] px-3 py-2 text-xs text-[#F8FAFC] font-mono"
                  />
                  {res && (
                    <p className={`text-[11px] font-mono break-words ${res.ok ? 'text-[#22C55E]' : 'text-[#EF4444]'}`}>
                      {res.detail}
                    </p>
                  )}
                </div>
              );
            })}
          </div>
        </div>

        {/* Budget & Local Ollama */}
        <div className="rounded-2xl border border-white/10 bg-[#151A24] p-6 space-y-4">
          <h2 className="text-sm font-semibold">Budgets, Safety Limits & Local Ollama</h2>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div>
              <label className="block text-xs text-[#94A3B8] mb-1">Max Tokens / Workflow</label>
              <input
                type="number"
                value={form.max_tokens_per_workflow}
                onChange={(e) => setForm({ ...form, max_tokens_per_workflow: Number(e.target.value) })}
                className="w-full rounded-xl border border-white/10 bg-[#0E1118] px-3 py-2 text-xs font-mono text-[#F8FAFC]"
              />
            </div>
            <div>
              <label className="block text-xs text-[#94A3B8] mb-1">Max Est. Cost (USD)</label>
              <input
                type="number"
                step="0.5"
                value={form.max_cost_usd_per_workflow}
                onChange={(e) => setForm({ ...form, max_cost_usd_per_workflow: Number(e.target.value) })}
                className="w-full rounded-xl border border-white/10 bg-[#0E1118] px-3 py-2 text-xs font-mono text-[#F8FAFC]"
              />
            </div>
            <div>
              <label className="block text-xs text-[#94A3B8] mb-1">Ollama Base URL (Local Mode)</label>
              <div className="flex gap-2">
                <input
                  value={form.ollama_base_url}
                  onChange={(e) => setForm({ ...form, ollama_base_url: e.target.value })}
                  className="flex-1 rounded-xl border border-white/10 bg-[#0E1118] px-3 py-2 text-xs font-mono text-[#F8FAFC]"
                />
                <button
                  type="button"
                  onClick={() => void testProviderConnection('ollama')}
                  disabled={testingProvider === 'ollama'}
                  className="rounded-xl border border-white/10 bg-[#0E1118] px-3 py-2 text-xs font-medium text-[#06B6D4] hover:border-[#06B6D4]/50 shrink-0"
                >
                  {testingProvider === 'ollama' ? 'Testing...' : 'Test Ollama'}
                </button>
              </div>
              {testResults.ollama && (
                <p className={`mt-1.5 text-[11px] font-mono break-words ${testResults.ollama.ok ? 'text-[#22C55E]' : 'text-[#EF4444]'}`}>
                  {testResults.ollama.detail}
                </p>
              )}
            </div>
          </div>

          <button
            type="submit"
            className="inline-flex items-center gap-2 rounded-xl bg-[#8B5CF6] px-6 py-2.5 text-sm font-semibold text-white hover:bg-[#7C3AED] shadow-md shadow-[#8B5CF6]/20 transition"
          >
            <Save className="h-4 w-4" /> Save Configuration
          </button>
        </div>
      </form>
    </div>
  );
}
