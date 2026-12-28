import { useEffect } from 'react';
import { useAppStore } from '@/store/useAppStore';

export function useProjectSocket(projectId: string | null, onEvent?: (ev: Record<string, unknown>) => void) {
  const token = useAppStore((s) => s.token);

  useEffect(() => {
    if (!projectId || !token) return;
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const host = window.location.host;
    const wsBase = import.meta.env.VITE_WS_BASE_URL || `${protocol}//${host}/api/v1`;
    const url = `${wsBase}/ws/projects/${projectId}?after_sequence=0&token=${encodeURIComponent(token)}`;
    const ws = new WebSocket(url);

    ws.onmessage = (msg) => {
      try {
        const parsed = JSON.parse(msg.data);
        if (parsed?.event_type && parsed.event_type !== 'pong') {
          onEvent?.(parsed);
        }
      } catch {
        // Ignore malformed frame
      }
    };

    const timer = window.setInterval(() => {
      if (ws.readyState === WebSocket.OPEN) {
        ws.send('ping');
      }
    }, 25000);

    return () => {
      window.clearInterval(timer);
      ws.close();
    };
  }, [projectId, token, onEvent]);
}
