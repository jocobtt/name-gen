"use client";

import { useState } from "react";
import { Loader2, Send } from "lucide-react";
import { ChatMessage } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

interface RefineChatProps {
  messages: ChatMessage[];
  loading: boolean;
  status: string;
  onSend: (message: string) => void;
}

const SUGGESTIONS = [
  "More like my liked names, but shorter",
  "Less trendy, more classic",
  "What about Clara?",
];

export function RefineChat({ messages, loading, status, onSend }: RefineChatProps) {
  const [draft, setDraft] = useState("");

  const send = (text: string) => {
    const message = text.trim();
    if (!message || loading) return;
    setDraft("");
    onSend(message);
  };

  return (
    <div className="rounded-xl border bg-card p-4 shadow-sm">
      <h3 className="mb-1 text-sm font-semibold">Refine these results</h3>
      <p className="mb-3 text-xs text-muted-foreground">
        Ask for changes in your own words. Your family details and avoid list always apply.
      </p>

      {messages.length > 0 && (
        <div className="mb-3 max-h-64 space-y-2 overflow-y-auto" aria-live="polite">
          {messages.map((m, i) => (
            <div
              key={i}
              className={`rounded-lg px-3 py-2 text-sm ${
                m.role === "user" ? "ml-8 bg-primary/10" : "mr-8 bg-muted"
              }`}
            >
              {m.content}
            </div>
          ))}
        </div>
      )}

      {loading && (
        <p className="mb-3 flex items-center gap-2 text-xs text-muted-foreground">
          <Loader2 className="h-3 w-3 animate-spin" />
          {status || "Thinking…"}
        </p>
      )}

      {messages.length === 0 && (
        <div className="mb-3 flex flex-wrap gap-2">
          {SUGGESTIONS.map((s) => (
            <Button key={s} variant="outline" size="sm" disabled={loading} onClick={() => send(s)}>
              {s}
            </Button>
          ))}
        </div>
      )}

      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          send(draft);
        }}
      >
        <Input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="e.g. shorter, starting with L, nothing like Hazel…"
          disabled={loading}
        />
        <Button type="submit" disabled={loading || !draft.trim()} aria-label="Send">
          <Send className="h-4 w-4" />
        </Button>
      </form>
    </div>
  );
}
