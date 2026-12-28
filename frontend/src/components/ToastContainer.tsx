import { AnimatePresence, motion } from 'framer-motion';
import { CheckCircle2, AlertTriangle, XCircle, Info, X } from 'lucide-react';
import { useAppStore } from '@/store/useAppStore';

export function ToastContainer() {
  const toasts = useAppStore((s) => s.toasts);
  const removeToast = useAppStore((s) => s.removeToast);

  return (
    <div className="fixed top-16 right-4 z-50 flex flex-col gap-2 max-w-sm w-full pointer-events-none">
      <AnimatePresence>
        {toasts.map((t) => {
          const Icon =
            t.type === 'success'
              ? CheckCircle2
              : t.type === 'warning'
                ? AlertTriangle
                : t.type === 'error'
                  ? XCircle
                  : Info;
          const borderClass =
            t.type === 'success'
              ? 'border-[#22C55E]/40'
              : t.type === 'warning'
                ? 'border-[#F59E0B]/40'
                : t.type === 'error'
                  ? 'border-[#EF4444]/40'
                  : 'border-[#06B6D4]/40';
          const iconColor =
            t.type === 'success'
              ? 'text-[#22C55E]'
              : t.type === 'warning'
                ? 'text-[#F59E0B]'
                : t.type === 'error'
                  ? 'text-[#EF4444]'
                  : 'text-[#06B6D4]';

          return (
            <motion.div
              key={t.id}
              initial={{ opacity: 0, x: 24, scale: 0.96 }}
              animate={{ opacity: 1, x: 0, scale: 1 }}
              exit={{ opacity: 0, x: 24, scale: 0.96 }}
              transition={{ duration: 0.18 }}
              role="status"
              className={`pointer-events-auto flex items-start gap-3 rounded-xl border ${borderClass} bg-[#191F2B] p-3.5 shadow-xl backdrop-blur-md`}
            >
              <Icon className={`h-5 w-5 shrink-0 mt-0.5 ${iconColor}`} />
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-[#F8FAFC]">{t.title}</p>
                {t.description && (
                  <p className="mt-0.5 text-xs text-[#94A3B8] break-words">{t.description}</p>
                )}
              </div>
              <button
                onClick={() => removeToast(t.id)}
                aria-label="Dismiss notification"
                className="text-[#94A3B8] hover:text-[#F8FAFC]"
              >
                <X className="h-4 w-4" />
              </button>
            </motion.div>
          );
        })}
      </AnimatePresence>
    </div>
  );
}
