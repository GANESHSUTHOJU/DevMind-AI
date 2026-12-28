import type { ReactNode } from 'react';
import { motion } from 'framer-motion';

export function PageTransition({ children }: { children: ReactNode }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: -4 }}
      transition={{ duration: 0.22, ease: 'easeOut' }}
      className="h-full"
    >
      {children}
    </motion.div>
  );
}

export function StaggerGrid({ children, className = '' }: { children: ReactNode; className?: string }) {
  return (
    <motion.div
      initial="hidden"
      animate="visible"
      variants={{
        hidden: {},
        visible: { transition: { staggerChildren: 0.04 } },
      }}
      className={className}
    >
      {children}
    </motion.div>
  );
}

export function StaggerItem({ children, className = '' }: { children: ReactNode; className?: string }) {
  return (
    <motion.div
      variants={{
        hidden: { opacity: 0, y: 10 },
        visible: { opacity: 1, y: 0, transition: { duration: 0.24, ease: 'easeOut' } },
      }}
      whileHover={{ y: -2 }}
      transition={{ duration: 0.16 }}
      className={className}
    >
      {children}
    </motion.div>
  );
}

export function LivePulseDot({ active = true, color = '#22C55E' }: { active?: boolean; color?: string }) {
  return (
    <span className="relative flex h-2 w-2 shrink-0">
      {active && (
        <span
          style={{ backgroundColor: color }}
          className="animate-ping absolute inline-flex h-full w-full rounded-full opacity-60"
        />
      )}
      <span
        style={{ backgroundColor: color }}
        className="relative inline-flex rounded-full h-2 w-2"
      />
    </span>
  );
}
