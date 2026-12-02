"use client";

import { useState } from "react";
import { ChevronDown, Heart, Sparkles, ThumbsDown } from "lucide-react";
import { NameCandidate, REJECT_REASONS, RejectReason } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

const SCORE_LABELS: Record<string, string> = {
  trend: "Trend",
  length: "Length",
  letter: "Starting letter",
  style: "Style",
  affinity: "Your taste",
};

interface ResultCardProps {
  candidate: NameCandidate;
  rank: number;
  isLiked: boolean;
  isRejected: boolean;
  loading: boolean;
  showFit: boolean;
  onToggleLike: (name: string) => void;
  onToggleReject: (name: string) => void;
  onRejectReason: (name: string, reason: RejectReason) => void;
  onFindSimilar: (name: string) => void;
}

export function ResultCard({
  candidate,
  rank,
  isLiked,
  isRejected,
  loading,
  showFit,
  onToggleLike,
  onToggleReject,
  onRejectReason,
  onFindSimilar,
}: ResultCardProps) {
  const [open, setOpen] = useState(false);
  // Ask "why not?" only right after the user rejects, never for rejections restored on reload
  const [askWhy, setAskWhy] = useState(false);
  const hasMeaning = candidate.meaning && candidate.meaning !== "–";
  const fit = Math.round(candidate.score * 100);

  return (
    <article
      className={cn(
        "rounded-xl border bg-card transition-opacity",
        rank === 0 && "border-primary/40 ring-1 ring-primary/20",
        isRejected && "opacity-50"
      )}
    >
      <div className="flex items-start gap-3 p-4">
        <span className="mt-1.5 flex size-6 shrink-0 items-center justify-center rounded-full bg-secondary text-xs font-semibold text-secondary-foreground">
          {rank + 1}
        </span>

        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-baseline gap-x-2">
            <h3 className="text-2xl font-bold tracking-tight">{candidate.name}</h3>
            {candidate.nickname && candidate.nickname !== candidate.name && (
              <span className="text-sm text-muted-foreground">“{candidate.nickname}”</span>
            )}
          </div>
          <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
            <Badge variant="outline" className="capitalize">
              {candidate.origin}
            </Badge>
            {showFit && <Badge variant={fit >= 70 ? "default" : "secondary"}>{fit}% fit</Badge>}
          </div>
          {hasMeaning && (
            <p className="mt-2 line-clamp-2 text-sm text-muted-foreground">{candidate.meaning}</p>
          )}
        </div>

        <div className="flex shrink-0 gap-1">
          <Button
            variant="ghost"
            size="icon"
            onClick={() => onToggleLike(candidate.name)}
            className={isLiked ? "text-red-500 hover:text-red-600" : "text-muted-foreground"}
            aria-label={isLiked ? `Remove ${candidate.name} from shortlist` : `Like ${candidate.name}`}
            aria-pressed={isLiked}
          >
            <Heart className={cn("size-5", isLiked && "fill-current")} />
          </Button>
          <Button
            variant="ghost"
            size="icon"
            onClick={() => {
              setAskWhy(!isRejected);
              onToggleReject(candidate.name);
            }}
            className={isRejected ? "text-foreground" : "text-muted-foreground"}
            aria-label={isRejected ? `Undo rejecting ${candidate.name}` : `Not for us: ${candidate.name}`}
            aria-pressed={isRejected}
          >
            <ThumbsDown className={cn("size-5", isRejected && "fill-current")} />
          </Button>
        </div>
      </div>

      {isRejected && askWhy && (
        <div className="flex flex-wrap items-center gap-1.5 border-t px-4 py-2" role="group" aria-label="Why not?">
          <span className="text-xs text-muted-foreground">Why not? (optional)</span>
          {REJECT_REASONS.map((r) => (
            <Button
              key={r.id}
              variant="outline"
              size="sm"
              className="h-6 px-2 text-xs"
              onClick={() => {
                onRejectReason(candidate.name, r.id);
                setAskWhy(false);
              }}
            >
              {r.label}
            </Button>
          ))}
          <Button variant="ghost" size="sm" className="h-6 px-2 text-xs" onClick={() => setAskWhy(false)}>
            Skip
          </Button>
        </div>
      )}

      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="flex w-full items-center justify-between border-t px-4 py-2 text-xs font-medium text-muted-foreground transition-colors hover:bg-muted/60"
      >
        {open ? "Hide details" : "Why this name & details"}
        <ChevronDown className={cn("size-4 transition-transform", open && "rotate-180")} />
      </button>

      {open && (
        <div className="space-y-4 border-t px-4 py-4">
          {candidate.why_this_name && (
            <p className="text-sm italic text-muted-foreground">{candidate.why_this_name}</p>
          )}

          {candidate.score_breakdown && (
            <div className="space-y-1.5">
              {Object.keys(SCORE_LABELS).map((key) => {
                const val = (candidate.score_breakdown as unknown as Record<string, number | undefined>)[key];
                if (val === undefined) return null;
                return (
                  <div key={key} className="flex items-center gap-2">
                    <span className="w-28 text-xs text-muted-foreground">{SCORE_LABELS[key]}</span>
                    <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-muted">
                      <div className="h-full bg-primary/70" style={{ width: `${val * 100}%` }} />
                    </div>
                    <span className="w-9 text-right text-xs text-muted-foreground">
                      {Math.round(val * 100)}%
                    </span>
                  </div>
                );
              })}
            </div>
          )}

          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <span className="text-xs text-muted-foreground">Rarity</span>
              <div className="flex gap-1" aria-label={`Rarity ${Math.round(candidate.uniqueness * 5)} of 5`}>
                {Array.from({ length: 5 }, (_, i) => (
                  <div
                    key={i}
                    className={cn(
                      "size-2.5 rounded-full",
                      i < Math.round(candidate.uniqueness * 5) ? "bg-primary" : "bg-muted"
                    )}
                  />
                ))}
              </div>
            </div>
            <Button variant="outline" size="sm" onClick={() => onFindSimilar(candidate.name)} disabled={loading}>
              <Sparkles className="size-4" />
              Find similar
            </Button>
          </div>
        </div>
      )}
    </article>
  );
}
