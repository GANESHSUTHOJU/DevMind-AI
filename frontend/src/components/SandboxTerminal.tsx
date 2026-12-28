import { useEffect, useRef } from 'react';
import { Terminal } from '@xterm/xterm';
import { FitAddon } from '@xterm/addon-fit';
import '@xterm/xterm/css/xterm.css';

interface SandboxTerminalProps {
  logs: string;
  theme: 'dark' | 'light';
  onExecuteCommand: (cmd: string) => void;
}

export function SandboxTerminal({ logs, theme, onExecuteCommand }: SandboxTerminalProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const termRef = useRef<Terminal | null>(null);
  const fitRef = useRef<FitAddon | null>(null);
  const writtenLenRef = useRef(0);
  const inputBufferRef = useRef('');
  const onExecuteRef = useRef(onExecuteCommand);
  onExecuteRef.current = onExecuteCommand;

  useEffect(() => {
    if (!containerRef.current) return;
    const term = new Terminal({
      cursorBlink: true,
      fontSize: 12,
      fontFamily: 'JetBrains Mono, monospace',
      convertEol: true,
      theme:
        theme === 'dark'
          ? { background: '#0D1017', foreground: '#E2E8F0', cursor: '#8B5CF6' }
          : { background: '#F8FAFC', foreground: '#0F172A', cursor: '#7C3AED' },
    });
    const fitAddon = new FitAddon();
    term.loadAddon(fitAddon);
    term.open(containerRef.current);
    const rafId = window.requestAnimationFrame(() => {
      if (!containerRef.current || containerRef.current.clientWidth === 0 || containerRef.current.clientHeight === 0) {
        return;
      }
      try {
        fitAddon.fit();
      } catch {
        // ignore initial fit errors when hidden
      }
    });

    term.write('\x1b[36m$ \x1b[0m');

    term.onData((data) => {
      if (data === '\r') {
        const cmd = inputBufferRef.current.trim();
        term.write('\r\n');
        inputBufferRef.current = '';
        if (cmd) {
          onExecuteRef.current(cmd);
        } else {
          term.write('\x1b[36m$ \x1b[0m');
        }
      } else if (data === '\x7f') {
        if (inputBufferRef.current.length > 0) {
          inputBufferRef.current = inputBufferRef.current.slice(0, -1);
          term.write('\b \b');
        }
      } else if (data >= ' ') {
        inputBufferRef.current += data;
        term.write(data);
      }
    });

    const onResize = () => {
      if (!containerRef.current || containerRef.current.clientWidth === 0 || containerRef.current.clientHeight === 0) {
        return;
      }
      try {
        fitAddon.fit();
      } catch {
        // ignore
      }
    };
    window.addEventListener('resize', onResize);
    termRef.current = term;
    fitRef.current = fitAddon;
    writtenLenRef.current = 0;

    return () => {
      window.cancelAnimationFrame(rafId);
      window.removeEventListener('resize', onResize);
      term.dispose();
      termRef.current = null;
      fitRef.current = null;
    };
  }, [theme]);

  useEffect(() => {
    const term = termRef.current;
    if (!term) return;
    if (logs.length < writtenLenRef.current) {
      term.clear();
      writtenLenRef.current = 0;
    }
    const delta = logs.slice(writtenLenRef.current);
    if (delta) {
      term.write(`\r\n${delta.replace(/\n/g, '\r\n')}\r\n\x1b[36m$ \x1b[0m`);
      writtenLenRef.current = logs.length;
    }
  }, [logs]);

  return <div ref={containerRef} className="w-full h-full min-h-[100px] overflow-hidden" />;
}
