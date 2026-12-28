import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { AnimatePresence, motion } from 'framer-motion';
import { ArrowLeft, Bot, CheckCircle2, Cpu, Eye, EyeOff, Lock, Moon, ShieldCheck, Sparkles, Sun, Terminal } from 'lucide-react';
import { api, formatApiError } from '@/services/api';
import { useAppStore } from '@/store/useAppStore';
import { LivePulseDot } from '@/components/MotionPrimitives';

const loginSchema = z.object({
  email_or_username: z.string().min(3, 'Enter email or username'),
  password: z.string().min(1, 'Password is required'),
});

const registerSchema = z.object({
  email: z.string().email('Valid email required'),
  username: z.string().min(3, 'Min 3 characters').regex(/^[a-zA-Z0-9_-]+$/, 'Alphanumeric, _ or - only'),
  full_name: z.string().optional(),
  password: z.string().min(8, 'Minimum 8 characters'),
});

type AuthTab = 'login' | 'register' | 'forgot' | 'reset';

export function AuthPage() {
  const [tab, setTab] = useState<AuthTab>('login');
  const [showPassword, setShowPassword] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [infoMsg, setInfoMsg] = useState('');
  const [forgotEmail, setForgotEmail] = useState('');
  const [resetToken, setResetToken] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [activeAgentIdx, setActiveAgentIdx] = useState(0);
  const navigate = useNavigate();
  const { setAuth, addToast, theme, toggleTheme } = useAppStore();

  useEffect(() => {
    const id = window.setInterval(() => {
      setActiveAgentIdx((i) => (i + 1) % 4);
    }, 1800);
    return () => window.clearInterval(id);
  }, []);

  const loginForm = useForm({ resolver: zodResolver(loginSchema) });
  const registerForm = useForm({ resolver: zodResolver(registerSchema) });

  const onLogin = loginForm.handleSubmit(async (data) => {
    setErrorMsg('');
    try {
      const res = await api.post('/auth/login', data);
      setAuth(res.data.user, res.data.access_token);
      addToast({ type: 'success', title: 'Signed in', description: `Welcome back, ${res.data.user.username}` });
      navigate('/dashboard');
    } catch (err) {
      setErrorMsg(formatApiError(err, 'Login failed'));
    }
  });

  const onRegister = registerForm.handleSubmit(async (data) => {
    setErrorMsg('');
    try {
      const res = await api.post('/auth/register', data);
      setAuth(res.data.user, res.data.access_token);
      addToast({ type: 'success', title: 'Account created', description: 'Workspace initialized.' });
      navigate('/dashboard');
    } catch (err) {
      setErrorMsg(formatApiError(err, 'Registration failed'));
    }
  });

  const onForgot = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg('');
    setInfoMsg('');
    try {
      const res = await api.post('/auth/forgot-password', { email: forgotEmail });
      setInfoMsg(
        res.data.dev_reset_token
          ? `Reset token issued (dev mode): ${res.data.dev_reset_token}`
          : res.data.message,
      );
      if (res.data.dev_reset_token) {
        setResetToken(res.data.dev_reset_token);
      }
    } catch (err) {
      setErrorMsg(formatApiError(err, 'Request failed'));
    }
  };

  const onReset = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg('');
    setInfoMsg('');
    try {
      await api.post('/auth/reset-password', { token: resetToken, new_password: newPassword });
      setInfoMsg('Password updated. You can now sign in.');
      setTab('login');
    } catch (err) {
      setErrorMsg(formatApiError(err, 'Reset failed'));
    }
  };

  return (
    <div className="min-h-screen grid grid-cols-1 lg:grid-cols-12 bg-[#090B10] devmind-ambient">
      {/* Left Branded Engineering Panel */}
      <div className="hidden lg:flex lg:col-span-5 flex-col justify-between border-r border-white/10 bg-[#0E1118] p-10 relative overflow-hidden">
        <div className="absolute inset-0 bg-dot-grid opacity-50 pointer-events-none" />
        {/* Floating Ambient Orbs */}
        <motion.div
          aria-hidden="true"
          animate={{ x: [0, 26, -10, 0], y: [0, -22, 12, 0] }}
          transition={{ duration: 13, repeat: Infinity, ease: 'easeInOut' }}
          className="pointer-events-none absolute -top-20 -left-16 h-64 w-64 rounded-full bg-[#8B5CF6]/20 blur-3xl"
        />
        <motion.div
          aria-hidden="true"
          animate={{ x: [0, -22, 14, 0], y: [0, 18, -14, 0] }}
          transition={{ duration: 15, repeat: Infinity, ease: 'easeInOut' }}
          className="pointer-events-none absolute -bottom-24 right-0 h-72 w-72 rounded-full bg-[#06B6D4]/15 blur-3xl"
        />
        <div className="relative z-10 flex items-center justify-between">
          <Link to="/" className="group flex items-center gap-2.5">
            <motion.div
              whileHover={{ rotate: 10, scale: 1.08 }}
              transition={{ type: 'spring', stiffness: 360, damping: 18 }}
              className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-[#8B5CF6] to-[#06B6D4] text-white shadow-md shadow-[#8B5CF6]/25"
            >
              <Cpu className="h-5 w-5" />
            </motion.div>
            <span className="font-bold text-base text-[#F8FAFC]">DevMind AI</span>
          </Link>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-[#151A24] px-2.5 py-0.5 font-mono text-[10px] text-[#06B6D4]">
            <LivePulseDot color="#06B6D4" />
            OS v2.0
          </span>
        </div>

        <motion.div
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.4, ease: 'easeOut' }}
          className="relative z-10 space-y-6"
        >
          <h2 className="text-3xl font-bold tracking-tight text-[#F8FAFC] leading-tight">
            One developer. Eighteen specialized AI agents.
          </h2>
          <p className="text-sm text-[#94A3B8] leading-relaxed">
            Plan architectures, write tested full-stack code, run deterministic security scans, and ship with human-in-the-loop control.
          </p>
          <div className="space-y-3 pt-2">
            {[
              { icon: Bot, text: 'LangGraph multi-agent orchestration with checkpoints' },
              { icon: ShieldCheck, text: 'Argon2id auth + Fernet-encrypted API key vault' },
              { icon: Terminal, text: 'Isolated non-root Docker sandbox execution' },
              { icon: CheckCircle2, text: 'Hybrid BM25 + semantic RAG & 4-tier memory' },
            ].map((item, idx) => {
              const Icon = item.icon;
              return (
                <motion.div
                  key={item.text}
                  initial={{ opacity: 0, x: -12 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ duration: 0.32, delay: 0.1 + idx * 0.07 }}
                  whileHover={{ x: 4 }}
                  className="flex items-center gap-3 text-xs text-[#E2E8F0]"
                >
                  <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#8B5CF6]/15 border border-[#8B5CF6]/30 shrink-0">
                    <Icon className="h-3.5 w-3.5 text-[#8B5CF6]" />
                  </div>
                  <span>{item.text}</span>
                </motion.div>
              );
            })}
          </div>

          {/* Animated Multi-Agent Pipeline Card (theme-aware) */}
          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.4, delay: 0.38 }}
            className="rounded-2xl border border-white/10 bg-[#151A24] p-4 space-y-3"
          >
            <div className="flex items-center justify-between text-[10px] font-mono text-[#94A3B8]">
              <span className="flex items-center gap-1.5 text-[#C4B5FD] font-semibold">
                <Sparkles className="h-3.5 w-3.5 text-[#8B5CF6]" /> Orchestration Signal Mesh
              </span>
              <span className="inline-flex items-center gap-1.5 text-[#22C55E] font-semibold">
                <LivePulseDot color="#22C55E" /> 18 Roles Online
              </span>
            </div>
            <div className="h-1.5 w-full rounded-full bg-white/10 overflow-hidden">
              <motion.div
                animate={{ width: `${((activeAgentIdx + 1) / 4) * 100}%` }}
                transition={{ type: 'spring', stiffness: 260, damping: 26 }}
                className="h-full rounded-full bg-gradient-to-r from-[#8B5CF6] to-[#06B6D4]"
              />
            </div>
            <div className="grid grid-cols-4 gap-2 text-[10px] font-mono">
              {['Supervisor', 'Architect', 'Engineer', 'Security'].map((role, i) => {
                const isActive = activeAgentIdx === i;
                return (
                  <div
                    key={role}
                    className={`relative rounded-lg border px-2 py-1.5 text-center transition-colors overflow-hidden ${
                      isActive
                        ? 'border-[#8B5CF6] text-white font-semibold'
                        : 'border-white/10 bg-[#0E1118] text-[#94A3B8]'
                    }`}
                  >
                    {isActive && (
                      <motion.span
                        layoutId="authAgentGlow"
                        transition={{ type: 'spring', stiffness: 380, damping: 30 }}
                        className="absolute inset-0 rounded-lg bg-[#8B5CF6]"
                      />
                    )}
                    <span className="relative z-10">{role}</span>
                  </div>
                );
              })}
            </div>
          </motion.div>
        </motion.div>

        <div className="relative z-10 text-xs text-[#94A3B8]">
          Think. Build. Debug. Deploy. Autonomously.
        </div>
      </div>

      {/* Right Auth Card */}
      <div className="lg:col-span-7 flex items-center justify-center px-4 py-10 relative overflow-hidden">
        <motion.div
          aria-hidden="true"
          animate={{ x: [0, -18, 12, 0], y: [0, 14, -10, 0] }}
          transition={{ duration: 14, repeat: Infinity, ease: 'easeInOut' }}
          className="pointer-events-none absolute top-16 right-16 h-56 w-56 rounded-full bg-[#8B5CF6]/12 blur-3xl"
        />
        <motion.div
          initial={{ opacity: 0, y: 16, scale: 0.98 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          transition={{ duration: 0.35, ease: 'easeOut' }}
          className="relative z-10 w-full max-w-md rounded-2xl border border-white/10 bg-[#151A24] p-7 shadow-2xl overflow-hidden"
        >
          <div className="absolute inset-x-0 top-0 h-1 bg-gradient-to-r from-[#8B5CF6] via-[#06B6D4] to-[#8B5CF6]" />
          <div className="mb-4">
            <Link
              to="/"
              className="inline-flex items-center gap-1.5 rounded-lg border border-white/10 bg-[#0E1118] px-2.5 py-1 text-xs font-medium text-[#94A3B8] hover:text-[#F8FAFC] hover:border-[#8B5CF6]/40 transition"
            >
              <ArrowLeft className="h-3.5 w-3.5" /> Back to Landing Page
            </Link>
          </div>
          <div className="flex items-center justify-between gap-3 mb-6">
            <div className="flex items-center gap-3">
              <motion.div
                whileHover={{ rotate: -6, scale: 1.06 }}
                transition={{ type: 'spring', stiffness: 360, damping: 18 }}
                className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#8B5CF6]/20 border border-[#8B5CF6]/40"
              >
                <Cpu className="h-5 w-5 text-[#8B5CF6]" />
              </motion.div>
              <div>
                <h1 className="text-lg font-bold text-[#F8FAFC]">DevMind AI 2.0</h1>
                <p className="text-xs text-[#94A3B8] flex items-center gap-1">
                  <Lock className="h-3 w-3" /> Argon2id + Rotating Session Auth
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={toggleTheme}
              aria-label="Toggle theme"
              className="rounded-lg border border-white/10 p-2 text-[#94A3B8] hover:text-[#F8FAFC] transition-transform active:scale-95"
            >
              {theme === 'dark' ? <Sun className="h-4 w-4 text-[#F59E0B]" /> : <Moon className="h-4 w-4 text-[#8B5CF6]" />}
            </button>
          </div>

          <div className="flex gap-1 rounded-xl bg-[#0E1118] p-1 mb-5 text-xs border border-white/10">
            {(['login', 'register', 'forgot', 'reset'] as AuthTab[]).map((t) => (
              <button
                key={t}
                type="button"
                onClick={() => {
                  setTab(t);
                  setErrorMsg('');
                }}
                className={`relative flex-1 rounded-lg py-1.5 capitalize font-medium transition ${
                  tab === t ? 'text-white' : 'text-[#94A3B8] hover:text-[#F8FAFC]'
                }`}
              >
                {tab === t && (
                  <motion.span
                    layoutId="authTabPill"
                    transition={{ type: 'spring', stiffness: 420, damping: 32 }}
                    className="absolute inset-0 rounded-lg bg-[#8B5CF6]"
                  />
                )}
                <span className="relative z-10">{t}</span>
              </button>
            ))}
          </div>

          {errorMsg && (
            <motion.div
              initial={{ opacity: 0, y: -6, scale: 0.98 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              className="mb-4 rounded-xl border border-[#EF4444]/40 bg-[#EF4444]/10 px-3.5 py-2.5 text-xs text-[#FCA5A5]"
            >
              {errorMsg}
            </motion.div>
          )}
          {infoMsg && (
            <motion.div
              initial={{ opacity: 0, y: -6, scale: 0.98 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              className="mb-4 rounded-xl border border-[#22C55E]/40 bg-[#22C55E]/10 px-3.5 py-2.5 text-xs text-[#86EFAC] break-all"
            >
              {infoMsg}
            </motion.div>
          )}

          <AnimatePresence mode="wait">
          {tab === 'login' && (
            <motion.form
              key="login-form"
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={{ duration: 0.14, ease: 'easeOut' }}
              onSubmit={onLogin}
              className="space-y-4"
            >
              <div>
                <label className="block text-xs font-medium text-[#94A3B8] mb-1.5">Email or Username</label>
                <input
                  {...loginForm.register('email_or_username')}
                  className="w-full rounded-xl border border-white/10 bg-[#0E1118] px-3.5 py-2.5 text-sm text-[#F8FAFC] focus:border-[#8B5CF6] focus:outline-none"
                  placeholder="developer@company.com"
                />
                {loginForm.formState.errors.email_or_username && (
                  <p className="mt-1 text-xs text-[#EF4444]">
                    {String(loginForm.formState.errors.email_or_username.message)}
                  </p>
                )}
              </div>
              <div>
                <label className="block text-xs font-medium text-[#94A3B8] mb-1.5">Password</label>
                <div className="relative">
                  <input
                    type={showPassword ? 'text' : 'password'}
                    {...loginForm.register('password')}
                    className="w-full rounded-xl border border-white/10 bg-[#0E1118] px-3.5 py-2.5 pr-10 text-sm text-[#F8FAFC] focus:border-[#8B5CF6] focus:outline-none"
                    placeholder="••••••••"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    aria-label="Toggle password visibility"
                    className="absolute right-3 top-2.5 text-[#94A3B8] hover:text-[#F8FAFC]"
                  >
                    {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>
              </div>
              <motion.button
                whileHover={{ y: -1 }}
                whileTap={{ scale: 0.985 }}
                type="submit"
                disabled={loginForm.formState.isSubmitting}
                className="w-full rounded-xl bg-[#8B5CF6] py-2.5 text-sm font-semibold text-white hover:bg-[#7C3AED] shadow-md shadow-[#8B5CF6]/20 disabled:opacity-50 transition"
              >
                {loginForm.formState.isSubmitting ? 'Signing in...' : 'Sign In'}
              </motion.button>
            </motion.form>
          )}

          {tab === 'register' && (
            <motion.form
              key="register-form"
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={{ duration: 0.14, ease: 'easeOut' }}
              onSubmit={onRegister}
              className="space-y-3.5"
            >
              <div>
                <label className="block text-xs font-medium text-[#94A3B8] mb-1">Email</label>
                <input
                  {...registerForm.register('email')}
                  className="w-full rounded-xl border border-white/10 bg-[#0E1118] px-3.5 py-2 text-sm text-[#F8FAFC]"
                  placeholder="you@domain.com"
                />
                {registerForm.formState.errors.email && (
                  <p className="mt-1 text-xs text-[#EF4444]">{String(registerForm.formState.errors.email.message)}</p>
                )}
              </div>
              <div>
                <label className="block text-xs font-medium text-[#94A3B8] mb-1">Username</label>
                <input
                  {...registerForm.register('username')}
                  className="w-full rounded-xl border border-white/10 bg-[#0E1118] px-3.5 py-2 text-sm text-[#F8FAFC]"
                  placeholder="principal_dev"
                />
                {registerForm.formState.errors.username && (
                  <p className="mt-1 text-xs text-[#EF4444]">{String(registerForm.formState.errors.username.message)}</p>
                )}
              </div>
              <div>
                <label className="block text-xs font-medium text-[#94A3B8] mb-1">Full Name</label>
                <input
                  {...registerForm.register('full_name')}
                  className="w-full rounded-xl border border-white/10 bg-[#0E1118] px-3.5 py-2 text-sm text-[#F8FAFC]"
                  placeholder="Alex Rivera"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-[#94A3B8] mb-1">Password (min 8 chars)</label>
                <input
                  type="password"
                  {...registerForm.register('password')}
                  className="w-full rounded-xl border border-white/10 bg-[#0E1118] px-3.5 py-2 text-sm text-[#F8FAFC]"
                  placeholder="••••••••••••"
                />
                {registerForm.formState.errors.password && (
                  <p className="mt-1 text-xs text-[#EF4444]">{String(registerForm.formState.errors.password.message)}</p>
                )}
              </div>
              <motion.button
                whileHover={{ y: -1 }}
                whileTap={{ scale: 0.985 }}
                type="submit"
                disabled={registerForm.formState.isSubmitting}
                className="w-full rounded-xl bg-[#8B5CF6] py-2.5 text-sm font-semibold text-white hover:bg-[#7C3AED] shadow-md shadow-[#8B5CF6]/20 disabled:opacity-50 transition"
              >
                {registerForm.formState.isSubmitting ? 'Creating account...' : 'Create Account'}
              </motion.button>
            </motion.form>
          )}

          {tab === 'forgot' && (
            <motion.form
              key="forgot-form"
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={{ duration: 0.14, ease: 'easeOut' }}
              onSubmit={onForgot}
              className="space-y-4"
            >
              <div>
                <label className="block text-xs font-medium text-[#94A3B8] mb-1.5">Account Email</label>
                <input
                  type="email"
                  required
                  value={forgotEmail}
                  onChange={(e) => setForgotEmail(e.target.value)}
                  className="w-full rounded-xl border border-white/10 bg-[#0E1118] px-3.5 py-2.5 text-sm text-[#F8FAFC]"
                />
              </div>
              <motion.button
                whileHover={{ y: -1 }}
                whileTap={{ scale: 0.985 }}
                type="submit"
                className="w-full rounded-xl bg-[#8B5CF6] py-2.5 text-sm font-semibold text-white hover:bg-[#7C3AED] shadow-md shadow-[#8B5CF6]/20 transition"
              >
                Request Reset Token
              </motion.button>
            </motion.form>
          )}

          {tab === 'reset' && (
            <motion.form
              key="reset-form"
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={{ duration: 0.14, ease: 'easeOut' }}
              onSubmit={onReset}
              className="space-y-4"
            >
              <div>
                <label className="block text-xs font-medium text-[#94A3B8] mb-1.5">Reset Token</label>
                <input
                  required
                  value={resetToken}
                  onChange={(e) => setResetToken(e.target.value)}
                  className="w-full rounded-xl border border-white/10 bg-[#0E1118] px-3.5 py-2.5 text-sm text-[#F8FAFC] font-mono"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-[#94A3B8] mb-1.5">New Password</label>
                <input
                  type="password"
                  required
                  minLength={8}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  className="w-full rounded-xl border border-white/10 bg-[#0E1118] px-3.5 py-2.5 text-sm text-[#F8FAFC]"
                />
              </div>
              <motion.button
                whileHover={{ y: -1 }}
                whileTap={{ scale: 0.985 }}
                type="submit"
                className="w-full rounded-xl bg-[#8B5CF6] py-2.5 text-sm font-semibold text-white hover:bg-[#7C3AED] shadow-md shadow-[#8B5CF6]/20 transition"
              >
                Reset Password
              </motion.button>
            </motion.form>
          )}
          </AnimatePresence>
        </motion.div>
      </div>
    </div>
  );
}
