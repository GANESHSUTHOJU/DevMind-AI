import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import {
  ArrowRight,
  Bot,
  CheckCircle2,
  Code2,
  Cpu,
  FileCode2,
  GitBranch,
  Layers,
  Moon,
  ShieldCheck,
  Sparkles,
  Sun,
  Terminal,
  TestTube2,
  Workflow,
  Zap,
} from 'lucide-react';
import { useAppStore } from '@/store/useAppStore';
import { LivePulseDot, StaggerGrid, StaggerItem } from '@/components/MotionPrimitives';

const STAGES = [
  {
    id: 'plan',
    step: '01',
    short: 'Requirements & Plan',
    agent: 'Requirement + Planning + Architect',
    file: 'specs/architecture.json',
    detail: 'Transforms natural language, screenshots, or PDFs into acceptance criteria, dependency DAGs, and ADRs.',
    code: `{
  "workflow": "build_app",
  "active_agents": ["requirement_analyst", "planner", "architect"],
  "tasks": ["auth_api", "ui_components", "pytest_suite"],
  "human_gate": "awaiting_plan_approval"
}`,
  },
  {
    id: 'build',
    step: '02',
    short: 'Parallel Engineering',
    agent: 'Frontend + Backend + DB',
    file: 'app/main.py',
    detail: 'Writes typed React, FastAPI, and SQLAlchemy source files directly into versioned project storage.',
    code: `@router.post("/api/v1/auth/login")
async def login(body: LoginRequest, db: Session = Depends(get_db)):
    user = verify_credentials(db, body)
    return issue_rotating_session_tokens(user)`,
  },
  {
    id: 'heal',
    step: '03',
    short: 'Test & Self-Heal',
    agent: 'Testing + Debugging Agents',
    file: 'tests/test_auth.py',
    detail: 'Executes suites in non-root Docker sandboxes with bounded 3-attempt root-cause patching.',
    code: `sandbox: docker run --user 10001:10001 --cap-drop=ALL --network=none
pytest -q
✓ 9 passed in 1.42s · repair_attempts=0 · coverage=94%`,
  },
  {
    id: 'ship',
    step: '04',
    short: 'Audit & Deliver',
    agent: 'Security + Review + DevOps',
    file: 'docs/SECURITY_REPORT.md',
    detail: 'Runs deterministic AST/secret scans, generates code-grounded docs, and gates remote Git pushes.',
    code: `static_scan: 0 critical, 0 secrets leaked
docs_generated: ["README.md", "docs/API.md", "docs/ARCHITECTURE.md"]
git_push: awaiting_explicit_user_approval`,
  },
];

export function LandingPage() {
  const [activeIdx, setActiveIdx] = useState(0);
  const [pausedCycle, setPausedCycle] = useState(false);
  const activeStage = STAGES[activeIdx];
  const { theme, toggleTheme } = useAppStore();

  useEffect(() => {
    if (pausedCycle) return;
    const id = window.setInterval(() => {
      setActiveIdx((i) => (i + 1) % STAGES.length);
    }, 4000);
    return () => window.clearInterval(id);
  }, [pausedCycle]);

  const codeLines = activeStage.code.split('\n');

  return (
    <div className="min-h-screen bg-[#090B10] text-[#F8FAFC] devmind-ambient">
      {/* Frosted Top Navigation */}
      <header className="border-b border-white/10 bg-[#0E1118]/80 backdrop-blur-md sticky top-0 z-30">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-3.5">
          <div className="flex items-center gap-3">
            <motion.div
              whileHover={{ rotate: 8, scale: 1.06 }}
              transition={{ type: 'spring', stiffness: 360, damping: 20 }}
              className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-[#8B5CF6] to-[#06B6D4] text-white shadow-md shadow-[#8B5CF6]/25"
            >
              <Cpu className="h-5 w-5" />
            </motion.div>
            <div className="flex items-center gap-2">
              <span className="font-bold tracking-tight text-base">DevMind AI</span>
              <span className="rounded-full border border-[#8B5CF6]/30 bg-[#8B5CF6]/10 px-2 py-0.5 font-mono text-[10px] font-medium text-[#C4B5FD]">
                OS v2.0
              </span>
            </div>
          </div>

          <nav className="hidden md:flex items-center gap-7 text-sm font-medium text-[#94A3B8]">
            <a href="#pipeline" className="hover:text-[#F8FAFC] transition-colors">Pipeline</a>
            <a href="#capabilities" className="hover:text-[#F8FAFC] transition-colors">Architecture</a>
            <a href="#stack" className="hover:text-[#F8FAFC] transition-colors">Stack</a>
          </nav>

          <div className="flex items-center gap-2.5">
            <button
              onClick={toggleTheme}
              aria-label="Toggle theme"
              className="rounded-lg border border-white/10 bg-[#151A24] p-2 text-[#94A3B8] hover:text-[#F8FAFC] transition-transform active:scale-95"
            >
              {theme === 'dark' ? <Sun className="h-4 w-4 text-[#F59E0B]" /> : <Moon className="h-4 w-4 text-[#8B5CF6]" />}
            </button>
            <Link
              to="/auth"
              className="rounded-lg px-3.5 py-2 text-sm font-medium text-[#94A3B8] hover:text-[#F8FAFC] transition-colors"
            >
              Sign In
            </Link>
            <Link
              to="/dashboard"
              className="inline-flex items-center gap-2 rounded-lg bg-[#8B5CF6] px-4 py-2 text-sm font-semibold text-white hover:bg-[#7C3AED] shadow-md shadow-[#8B5CF6]/20 transition-all hover:-translate-y-0.5"
            >
              Start Building
              <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
        </div>
      </header>

      {/* Split Hero Section */}
      <section className="relative overflow-hidden border-b border-white/10">
        <div className="absolute inset-0 bg-dot-grid opacity-55 pointer-events-none" />
        {/* Ambient Drifting Glow Orbs */}
        <motion.div
          aria-hidden="true"
          animate={{ x: [0, 32, -14, 0], y: [0, -24, 14, 0], scale: [1, 1.08, 0.96, 1] }}
          transition={{ duration: 14, repeat: Infinity, ease: 'easeInOut' }}
          className="pointer-events-none absolute -top-24 left-1/4 h-72 w-72 rounded-full bg-[#8B5CF6]/20 blur-3xl"
        />
        <motion.div
          aria-hidden="true"
          animate={{ x: [0, -28, 18, 0], y: [0, 20, -16, 0], scale: [1, 0.94, 1.06, 1] }}
          transition={{ duration: 16, repeat: Infinity, ease: 'easeInOut' }}
          className="pointer-events-none absolute -bottom-24 right-1/5 h-80 w-80 rounded-full bg-[#06B6D4]/15 blur-3xl"
        />
        <div className="relative mx-auto max-w-7xl px-6 py-14 lg:py-20 grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
          {/* Left Hero Copy */}
          <motion.div
            initial={{ opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45, ease: 'easeOut' }}
            className="lg:col-span-6 space-y-6"
          >
            <motion.div
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ duration: 0.35, delay: 0.05 }}
              className="inline-flex items-center gap-2 rounded-full border border-[#8B5CF6]/30 bg-[#8B5CF6]/10 px-3.5 py-1 text-xs font-medium text-[#C4B5FD]"
            >
              <LivePulseDot color="#8B5CF6" />
              Think. Build. Debug. Deploy. Autonomously.
            </motion.div>

            <motion.h1
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.45, delay: 0.1 }}
              className="text-4xl sm:text-5xl font-bold tracking-tight text-[#F8FAFC] leading-[1.08]"
            >
              Your Autonomous AI Software Engineering Team.
            </motion.h1>

            <motion.p
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.45, delay: 0.16 }}
              className="text-base sm:text-lg text-[#94A3B8] leading-relaxed"
            >
              Transform ideas into production-ready software with intelligent agents that plan, build,
              test, debug, and deploy inside one unified engineering workspace.
            </motion.p>

            <motion.div
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.4, delay: 0.22 }}
              className="flex flex-wrap items-center gap-3.5 pt-1"
            >
              <Link
                to="/auth"
                className="group inline-flex items-center gap-2 rounded-xl bg-[#8B5CF6] px-6 py-3 text-sm font-semibold text-white hover:bg-[#7C3AED] shadow-lg shadow-[#8B5CF6]/25 transition-all hover:-translate-y-0.5 active:scale-[0.98]"
              >
                Start Building
                <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
              </Link>
              <Link
                to="/workspace"
                className="inline-flex items-center gap-2 rounded-xl border border-white/15 bg-[#151A24] px-6 py-3 text-sm font-semibold text-[#F8FAFC] hover:border-[#8B5CF6]/50 transition-all hover:-translate-y-0.5 active:scale-[0.98]"
              >
                Explore Platform
              </Link>
            </motion.div>

            <motion.div
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.4, delay: 0.28 }}
              className="grid grid-cols-3 gap-4 border-t border-white/10 pt-5 max-w-md"
            >
              <div className="transition-transform hover:-translate-y-0.5">
                <div className="text-2xl font-bold font-mono text-[#F8FAFC]">18</div>
                <div className="text-xs text-[#94A3B8]">Specialized Agents</div>
              </div>
              <div className="transition-transform hover:-translate-y-0.5">
                <div className="text-2xl font-bold font-mono text-[#06B6D4]">5 Modes</div>
                <div className="text-xs text-[#94A3B8]">LLM Routing Gateway</div>
              </div>
              <div className="transition-transform hover:-translate-y-0.5">
                <div className="text-2xl font-bold font-mono text-[#22C55E]">3-Step</div>
                <div className="text-xs text-[#94A3B8]">Bounded Self-Heal</div>
              </div>
            </motion.div>
          </motion.div>

          {/* Right Interactive Live IDE Showcase */}
          <motion.div
            initial={{ opacity: 0, y: 22, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            transition={{ duration: 0.5, delay: 0.12, ease: 'easeOut' }}
            whileHover={{ y: -4 }}
            onMouseEnter={() => setPausedCycle(true)}
            onMouseLeave={() => setPausedCycle(false)}
            className="lg:col-span-6 relative group"
          >
            <div
              aria-hidden="true"
              className="pointer-events-none absolute -inset-1 rounded-3xl bg-gradient-to-r from-[#8B5CF6]/25 via-[#06B6D4]/20 to-[#8B5CF6]/25 opacity-60 blur-xl transition-opacity duration-500 group-hover:opacity-95"
            />
            <div className="relative rounded-2xl border border-white/10 bg-[#151A24] shadow-2xl overflow-hidden">
              {/* Auto-Cycle Stage Progress Bar */}
              <div className="h-1 w-full bg-white/5 overflow-hidden">
                {!pausedCycle && (
                  <motion.div
                    key={activeStage.id}
                    initial={{ scaleX: 0 }}
                    animate={{ scaleX: 1 }}
                    transition={{ duration: 4, ease: 'linear' }}
                    style={{ transformOrigin: 'left center' }}
                    className="h-full w-full bg-gradient-to-r from-[#8B5CF6] via-[#06B6D4] to-[#22C55E]"
                  />
                )}
              </div>
              {/* Window Title Bar */}
              <div className="flex items-center justify-between border-b border-white/10 bg-[#0E1118] px-4 py-2.5">
                <div className="flex items-center gap-2">
                  <span className="h-2.5 w-2.5 rounded-full bg-[#EF4444]/80" />
                  <span className="h-2.5 w-2.5 rounded-full bg-[#F59E0B]/80" />
                  <span className="h-2.5 w-2.5 rounded-full bg-[#22C55E]/80" />
                  <span className="ml-2 font-mono text-[11px] text-[#94A3B8] flex items-center gap-1.5">
                    <Code2 className="h-3.5 w-3.5 text-[#8B5CF6]" />
                    {activeStage.file}
                  </span>
                </div>
                <span className="inline-flex items-center gap-1.5 rounded-full border border-[#06B6D4]/30 bg-[#06B6D4]/10 px-2.5 py-0.5 font-mono text-[10px] text-[#06B6D4]">
                  <LivePulseDot color="#06B6D4" />
                  Illustrative Preview
                </span>
              </div>

              {/* Stage Pill Tabs */}
              <div className="flex flex-wrap gap-1.5 border-b border-white/10 bg-[#151A24] px-3 py-2.5">
                {STAGES.map((st, idx) => {
                  const isActive = activeStage.id === st.id;
                  return (
                    <button
                      key={st.id}
                      onClick={() => {
                        setActiveIdx(idx);
                        setPausedCycle(true);
                      }}
                      className={`relative rounded-lg px-2.5 py-1 text-[11px] font-medium transition-colors ${
                        isActive ? 'text-white' : 'text-[#94A3B8] hover:text-[#F8FAFC]'
                      }`}
                    >
                      {isActive && (
                        <motion.span
                          layoutId="heroStagePill"
                          transition={{ type: 'spring', stiffness: 400, damping: 32 }}
                          className="absolute inset-0 rounded-lg bg-[#8B5CF6]"
                        />
                      )}
                      <span className="relative z-10 font-mono">
                        {st.step} · {st.short}
                      </span>
                    </button>
                  );
                })}
              </div>

              {/* Stage Code & Agent Output with Cascading Line Reveal */}
              <AnimatePresence mode="wait">
                <motion.div
                  key={activeStage.id}
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -6 }}
                  transition={{ duration: 0.22, ease: 'easeOut' }}
                  className="p-5 space-y-4 bg-[#090B10]"
                >
                  <div className="flex items-center justify-between text-xs">
                    <span className="inline-flex items-center gap-1.5 font-semibold text-[#F8FAFC]">
                      <Bot className="h-4 w-4 text-[#8B5CF6]" />
                      {activeStage.agent}
                    </span>
                    <span className="inline-flex items-center gap-1 font-mono text-[11px] text-[#22C55E]">
                      <CheckCircle2 className="h-3.5 w-3.5" /> Stage {activeStage.step} · {activeStage.short}
                    </span>
                  </div>

                  <p className="text-xs text-[#94A3B8] leading-relaxed">{activeStage.detail}</p>

                  <pre className="rounded-xl border border-white/10 bg-[#151A24] p-4 font-mono text-xs text-[#E2E8F0] overflow-x-auto leading-relaxed">
                    {codeLines.map((line, lineIdx) => (
                      <motion.div
                        key={`${activeStage.id}-line-${lineIdx}`}
                        initial={{ opacity: 0, x: -8 }}
                        animate={{ opacity: 1, x: 0 }}
                        transition={{ duration: 0.22, delay: lineIdx * 0.055, ease: 'easeOut' }}
                      >
                        {line || ' '}
                        {lineIdx === codeLines.length - 1 && (
                          <motion.span
                            aria-hidden="true"
                            animate={{ opacity: [1, 0, 1] }}
                            transition={{ duration: 0.9, repeat: Infinity, ease: 'linear' }}
                            className="inline-block ml-1 h-3.5 w-1.5 align-middle bg-[#06B6D4]"
                          />
                        )}
                      </motion.div>
                    ))}
                  </pre>

                  <div className="flex items-center justify-between pt-1 text-[11px] text-[#94A3B8]">
                    <span>Not live telemetry · Sign in to run real workflows</span>
                    <Link to="/auth" className="text-[#8B5CF6] font-semibold hover:underline">
                      Launch Workspace →
                    </Link>
                  </div>
                </motion.div>
              </AnimatePresence>
            </div>
          </motion.div>
        </div>
      </section>

      {/* Connected Multi-Agent Pipeline Strip */}
      <section id="pipeline" className="mx-auto max-w-7xl px-6 py-14">
        <div className="flex flex-wrap items-end justify-between gap-4 mb-8">
          <div>
            <div className="text-xs font-mono uppercase tracking-wider text-[#06B6D4] flex items-center gap-1.5">
              <Workflow className="h-3.5 w-3.5" /> Autonomous Engineering Flow
            </div>
            <h2 className="mt-1 text-2xl sm:text-3xl font-bold">From Natural Language to Verified Software</h2>
          </div>
          <span className="text-xs text-[#94A3B8]">Click any stage above or below to inspect its contract</span>
        </div>

        {/* Continuous Signal Progress Rail (replaces cramped dashed SVGs) */}
        <div className="hidden lg:block relative h-1.5 rounded-full bg-white/10 mb-5 overflow-hidden">
          <motion.div
            animate={{ width: `${((activeIdx + 1) / STAGES.length) * 100}%` }}
            transition={{ type: 'spring', stiffness: 220, damping: 28 }}
            className="h-full rounded-full bg-gradient-to-r from-[#8B5CF6] via-[#06B6D4] to-[#22C55E]"
          />
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {STAGES.map((st, idx) => {
            const active = activeStage.id === st.id;
            const completed = idx < activeIdx;
            return (
              <motion.button
                key={st.id}
                type="button"
                initial={{ opacity: 0, y: 14 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true, amount: 0.2 }}
                transition={{ duration: 0.35, delay: idx * 0.06 }}
                whileHover={{ y: -4 }}
                whileTap={{ scale: 0.985 }}
                onClick={() => {
                  setActiveIdx(idx);
                  setPausedCycle(true);
                }}
                className={`relative rounded-2xl border p-5 text-left transition-colors overflow-hidden card-elevated ${
                  active
                    ? 'border-[#8B5CF6] shadow-lg shadow-[#8B5CF6]/15'
                    : completed
                      ? 'border-[#06B6D4]/40 bg-[#151A24]'
                      : 'border-white/10 bg-[#151A24]'
                }`}
              >
                {active && (
                  <motion.span
                    layoutId="pipelineActiveSurface"
                    transition={{ type: 'spring', stiffness: 320, damping: 30 }}
                    className="absolute inset-0 bg-gradient-to-br from-[#8B5CF6]/15 via-[#06B6D4]/10 to-transparent pointer-events-none"
                  />
                )}
                <div className="relative z-10 flex items-center justify-between">
                  <span
                    className={`rounded-md px-2.5 py-0.5 font-mono text-[11px] border ${
                      active
                        ? 'bg-[#8B5CF6] text-white border-[#8B5CF6]'
                        : completed
                          ? 'bg-[#06B6D4]/15 text-[#06B6D4] border-[#06B6D4]/30'
                          : 'bg-[#0E1118] text-[#06B6D4] border-white/10'
                    }`}
                  >
                    Stage {st.step}
                  </span>
                  {active ? (
                    <LivePulseDot color="#8B5CF6" />
                  ) : completed ? (
                    <CheckCircle2 className="h-4 w-4 text-[#22C55E]" />
                  ) : (
                    <ArrowRight className="h-3.5 w-3.5 text-[#94A3B8]/60" />
                  )}
                </div>
                <div className="relative z-10 mt-3.5 text-sm font-semibold text-[#F8FAFC]">{st.short}</div>
                <div className="relative z-10 mt-1 text-xs text-[#94A3B8]">{st.agent}</div>
              </motion.button>
            );
          })}
        </div>
      </section>

      {/* Bento Capabilities Grid */}
      <section id="capabilities" className="mx-auto max-w-7xl px-6 py-12 border-t border-white/10">
        <div className="mb-8">
          <div className="text-xs font-mono uppercase tracking-wider text-[#8B5CF6] flex items-center gap-1.5">
            <Sparkles className="h-3.5 w-3.5" /> System Capabilities
          </div>
          <h2 className="mt-1 text-2xl sm:text-3xl font-bold">Built Like a Real Software Company</h2>
        </div>

        <StaggerGrid className="grid grid-cols-1 md:grid-cols-6 gap-4">
          {[
            {
              span: 'md:col-span-3',
              icon: Bot,
              accent: '#8B5CF6',
              title: '18 Specialized Agents on LangGraph',
              desc: 'Dynamic intent classification routes tasks only to needed roles—Supervisor, Requirements, Planner, Architect, Frontend/Backend/DB Engineers, QA, Debugger, Security, and Docs.',
            },
            {
              span: 'md:col-span-3',
              icon: Terminal,
              accent: '#06B6D4',
              title: 'Isolated Docker Sandbox & Self-Healing',
              desc: 'Untrusted execution runs inside non-root containers with dropped capabilities, strict CPU/RAM/PID caps, and zero host fallback, paired with a 3-attempt bounded repair engine.',
            },
            {
              span: 'md:col-span-2',
              icon: Layers,
              accent: '#22C55E',
              title: 'Hybrid & Corrective RAG',
              desc: 'AST Knowledge Graph, BM25 keyword + semantic vector fusion, and 4-tier secret-redacted project memory.',
            },
            {
              span: 'md:col-span-2',
              icon: ShieldCheck,
              accent: '#F59E0B',
              title: 'Deterministic Security',
              desc: 'AST vulnerability & secret scanning clearly separated from AI review recommendations.',
            },
            {
              span: 'md:col-span-2',
              icon: GitBranch,
              accent: '#8B5CF6',
              title: 'Approval-Gated GitOps',
              desc: 'Side-by-side version diffs, branch management, and explicit human approval before remote pushes.',
            },
          ].map((f) => {
            const Icon = f.icon;
            return (
              <StaggerItem
                key={f.title}
                className={`${f.span} rounded-2xl border border-white/10 bg-[#151A24] p-6 card-elevated flex flex-col justify-between`}
              >
                <div>
                  <div
                    style={{ backgroundColor: `${f.accent}18`, borderColor: `${f.accent}40` }}
                    className="inline-flex h-10 w-10 items-center justify-center rounded-xl border"
                  >
                    <Icon style={{ color: f.accent }} className="h-5 w-5" />
                  </div>
                  <h3 className="mt-4 text-base font-semibold text-[#F8FAFC]">{f.title}</h3>
                  <p className="mt-2 text-sm text-[#94A3B8] leading-relaxed">{f.desc}</p>
                </div>
              </StaggerItem>
            );
          })}
        </StaggerGrid>
      </section>

      {/* Tech Stack */}
      <section id="stack" className="mx-auto max-w-7xl px-6 py-10 border-t border-white/10">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <Zap className="h-4 w-4 text-[#06B6D4]" /> Powered By
          </div>
          <div className="flex flex-wrap gap-2">
            {[
              { icon: FileCode2, label: 'React 18 + TypeScript' },
              { icon: Code2, label: 'Monaco + React Flow' },
              { icon: Workflow, label: 'FastAPI + LangGraph' },
              { icon: TestTube2, label: 'Docker + Pytest' },
              { icon: Bot, label: 'Gemini / Groq / OpenRouter / OpenAI / Claude / Ollama' },
            ].map((t, idx) => {
              const Icon = t.icon;
              return (
                <motion.span
                  key={t.label}
                  initial={{ opacity: 0, y: 8 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  viewport={{ once: true }}
                  transition={{ duration: 0.25, delay: idx * 0.05 }}
                  whileHover={{ y: -2, scale: 1.02 }}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-white/10 bg-[#151A24] px-3 py-1.5 font-mono text-xs text-[#94A3B8] hover:border-[#8B5CF6]/40 transition-colors"
                >
                  <Icon className="h-3.5 w-3.5 text-[#8B5CF6]" />
                  {t.label}
                </motion.span>
              );
            })}
          </div>
        </div>
      </section>

      <footer className="border-t border-white/10 bg-[#0E1118] py-7 px-6 text-center text-xs text-[#94A3B8]">
        DevMind AI 2.0 · Autonomous Agentic Software Engineering Operating System
      </footer>
    </div>
  );
}
