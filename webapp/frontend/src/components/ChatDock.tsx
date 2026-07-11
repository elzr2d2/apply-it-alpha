import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import type { ChatDockProps } from "../contracts";

interface ChatMessage {
  role: "user" | "assistant";
  text: string;
}

export function ChatDock({ jobId, kind = "cv", onRevision }: ChatDockProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const logRef = useRef<HTMLDivElement | null>(null);

  // Keep the newest message in view as the transcript grows (chat logs read bottom-up).
  useEffect(() => {
    const el = logRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages]);

  const send = async () => {
    const text = input.trim();
    if (!text || loading) return;
    setMessages((m) => [...m, { role: "user", text }]);
    setInput("");
    setLoading(true);
    try {
      const resp = await api.adjust(jobId, text, kind);
      setMessages((m) => [
        ...m,
        {
          role: "assistant",
          text: `${resp.note}  ·  proposed revision #${resp.revision.rev_no} (truth audit: ${resp.truth_audit}) — review the diff and click Apply.`,
        },
      ]);
      onRevision?.();
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      setMessages((m) => [...m, { role: "assistant", text: `Error: ${message}` }]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="chatdock">
      <div className="muted">
        Adjustments are proposed, never auto-applied. Reorders wording from your existing draft only.
      </div>
      <div className="chatlog" aria-live="polite" ref={logRef}>
        {messages.map((m, i) => (
          <div key={i} className={`msg ${m.role}`}>{m.text}</div>
        ))}
      </div>
      <div className="chatinput">
        <input
          type="text"
          value={input}
          placeholder="Ask for an adjustment…"
          disabled={loading}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              void send();
            }
          }}
        />
        <button className="btn btn-primary" disabled={loading} onClick={() => void send()}>
          Send
        </button>
      </div>
    </div>
  );
}
