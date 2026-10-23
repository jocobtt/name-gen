"use client";

import { Heart, Lightbulb, Undo2, X } from "lucide-react";
import { ChatMessage } from "@/lib/types";
import { RefineChat } from "@/components/RefineChat";

interface SidePanelProps {
  likedNames: string[];
  rejectedNames: string[];
  taste: string | null;
  chat: ChatMessage[];
  chatLoading: boolean;
  chatStatus: string;
  onRemoveLiked: (name: string) => void;
  onUndoReject: (name: string) => void;
  onSend: (message: string) => void;
}

function Card({ children }: { children: React.ReactNode }) {
  return <div className="rounded-xl border bg-card p-4">{children}</div>;
}

export function SidePanel({
  likedNames,
  rejectedNames,
  taste,
  chat,
  chatLoading,
  chatStatus,
  onRemoveLiked,
  onUndoReject,
  onSend,
}: SidePanelProps) {
  return (
    <aside aria-label="Your shortlist and refinement" className="space-y-4">
      <Card>
        <h3 className="mb-2 flex items-center gap-1.5 text-sm font-semibold">
          <Heart className="size-4 text-red-500" />
          Your shortlist
          {likedNames.length > 0 && (
            <span className="text-xs font-normal text-muted-foreground">({likedNames.length})</span>
          )}
        </h3>
        {likedNames.length === 0 ? (
          <p className="text-xs text-muted-foreground">
            Tap the heart on names you like. They&apos;re saved here and teach the app your taste, so
            every new round gets closer.
          </p>
        ) : (
          <div className="flex flex-wrap gap-2">
            {likedNames.map((name) => (
              <span
                key={name}
                className="inline-flex items-center gap-1 rounded-full bg-primary px-3 py-1 text-sm font-medium text-primary-foreground"
              >
                {name}
                <button
                  type="button"
                  onClick={() => onRemoveLiked(name)}
                  className="transition-opacity hover:opacity-70"
                  aria-label={`Remove ${name} from shortlist`}
                >
                  <X className="size-3" />
                </button>
              </span>
            ))}
          </div>
        )}
        {taste && (
          <p className="mt-3 flex gap-1.5 border-t pt-3 text-xs text-muted-foreground">
            <Lightbulb className="mt-0.5 size-3.5 shrink-0 text-primary" />
            {taste}
          </p>
        )}
      </Card>

      <RefineChat messages={chat} loading={chatLoading} status={chatStatus} onSend={onSend} />

      {rejectedNames.length > 0 && (
        <details className="group rounded-xl border bg-card p-4">
          <summary className="cursor-pointer text-sm font-semibold marker:text-muted-foreground">
            Not for us ({rejectedNames.length})
          </summary>
          <div className="mt-3 flex flex-wrap gap-2">
            {rejectedNames.map((name) => (
              <span
                key={name}
                className="inline-flex items-center gap-1 rounded-full border bg-muted px-3 py-1 text-sm text-muted-foreground"
              >
                {name}
                <button
                  type="button"
                  onClick={() => onUndoReject(name)}
                  className="transition-colors hover:text-foreground"
                  aria-label={`Undo rejecting ${name}`}
                >
                  <Undo2 className="size-3" />
                </button>
              </span>
            ))}
          </div>
        </details>
      )}
    </aside>
  );
}
