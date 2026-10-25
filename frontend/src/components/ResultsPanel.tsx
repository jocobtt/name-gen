"use client";

import { useState } from "react";
import { Heart, Loader2, RefreshCw, Star, ThumbsDown } from "lucide-react";
import { NameCandidate, ProgressStep, RejectReason } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { ResultCard } from "@/components/ResultCard";
import { ProgressSteps } from "@/components/ProgressSteps";
import { cn } from "@/lib/utils";

interface ResultsPanelProps {
  current: NameCandidate[];
  seen: NameCandidate[];
  likedNames: string[];
  rejectedNames: string[];
  loading: boolean;
  progressSteps: ProgressStep[];
  onToggleLike: (name: string) => void;
  onToggleReject: (name: string) => void;
  onRejectReason: (name: string, reason: RejectReason) => void;
  onRate: (score: number) => void;
  onFindSimilar: (name: string) => void;
  onGenerate: () => void;
}

function RatingPrompt({ onRate }: { onRate: (score: number) => void }) {
  const [score, setScore] = useState<number | null>(null);
  if (score !== null) {
    return <p className="text-center text-xs text-muted-foreground">Thanks, that helps tune the suggestions.</p>;
  }
  return (
    <div className="flex flex-wrap items-center justify-center gap-2 text-xs text-muted-foreground">
      <span>How good were these suggestions?</span>
      <div className="flex" role="group" aria-label="Rate this round from 1 to 5">
        {[1, 2, 3, 4, 5].map((n) => (
          <Button
            key={n}
            variant="ghost"
            size="icon-sm"
            aria-label={`${n} out of 5`}
            onClick={() => {
              setScore(n);
              onRate(n);
            }}
          >
            <Star className="size-4" />
          </Button>
        ))}
      </div>
    </div>
  );
}

function SkeletonCard() {
  return (
    <div className="animate-pulse rounded-xl border bg-card p-4" aria-hidden>
      <div className="flex gap-3">
        <div className="size-6 rounded-full bg-muted" />
        <div className="flex-1 space-y-2.5">
          <div className="h-6 w-40 rounded bg-muted" />
          <div className="h-4 w-24 rounded bg-muted" />
          <div className="h-3.5 w-3/4 rounded bg-muted" />
        </div>
      </div>
    </div>
  );
}

export function ResultsPanel({
  current,
  seen,
  likedNames,
  rejectedNames,
  loading,
  progressSteps,
  onToggleLike,
  onToggleReject,
  onRejectReason,
  onRate,
  onFindSimilar,
  onGenerate,
}: ResultsPanelProps) {
  const [tab, setTab] = useState<"current" | "seen">("current");

  const currentNames = new Set(current.map((c) => c.name));
  const earlier = seen.filter((c) => !currentNames.has(c.name));
  // A fit % only means something once scores differ (i.e. the app has your taste to go on)
  const showFit = new Set(current.map((c) => Math.round(c.score * 100))).size > 1;

  return (
    <section aria-label="Name suggestions" className="min-w-0 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div role="tablist" className="inline-flex rounded-lg bg-muted p-1 text-sm">
          {(
            [
              ["current", "This round"],
              ["seen", `Seen before (${earlier.length})`],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              role="tab"
              aria-selected={tab === id}
              onClick={() => setTab(id)}
              className={cn(
                "rounded-md px-3 py-1 font-medium transition-colors",
                tab === id ? "bg-card text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground"
              )}
            >
              {label}
            </button>
          ))}
        </div>

        <Button onClick={onGenerate} disabled={loading} className="shadow-md shadow-primary/25">
          {loading ? <Loader2 className="size-4 animate-spin" /> : <RefreshCw className="size-4" />}
          Find more names
        </Button>
      </div>

      {tab === "current" && (
        <div className="space-y-3">
          {loading && current.length === 0 && (
            <>
              <ProgressSteps steps={progressSteps} loading={loading} />
              <SkeletonCard />
              <SkeletonCard />
              <SkeletonCard />
            </>
          )}

          {!loading && current.length === 0 && (
            <div className="rounded-xl border border-dashed bg-card/60 p-8 text-center text-sm text-muted-foreground">
              {earlier.length > 0
                ? "Pick up where you left off — press “Find more names” for a fresh batch."
                : "Your suggestions will appear here."}
            </div>
          )}

          {current.map((candidate, i) => (
            <ResultCard
              key={candidate.name}
              candidate={candidate}
              rank={i}
              isLiked={likedNames.includes(candidate.name)}
              isRejected={rejectedNames.includes(candidate.name)}
              loading={loading}
              showFit={showFit}
              onToggleLike={onToggleLike}
              onToggleReject={onToggleReject}
              onRejectReason={onRejectReason}
              onFindSimilar={onFindSimilar}
            />
          ))}

          {/* Keyed by the round's names, so each new round asks again */}
          {!loading && current.length > 0 && (
            <RatingPrompt key={current.map((c) => c.name).join("|")} onRate={onRate} />
          )}
        </div>
      )}

      {tab === "seen" && (
        <div className="overflow-hidden rounded-xl border bg-card">
          {earlier.length === 0 ? (
            <p className="p-8 text-center text-sm text-muted-foreground">
              Names from earlier rounds will collect here, so nothing you passed over is lost.
            </p>
          ) : (
            <ul className="divide-y">
              {earlier.map((c) => {
                const liked = likedNames.includes(c.name);
                const rejected = rejectedNames.includes(c.name);
                return (
                  <li key={c.name} className={cn("flex items-center gap-3 px-4 py-2.5", rejected && "opacity-50")}>
                    <div className="min-w-0 flex-1">
                      <span className="font-semibold">{c.name}</span>
                      <span className="ml-2 text-xs capitalize text-muted-foreground">{c.origin}</span>
                      {c.meaning && c.meaning !== "–" && (
                        <p className="truncate text-xs text-muted-foreground">{c.meaning}</p>
                      )}
                    </div>
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      onClick={() => onToggleLike(c.name)}
                      className={liked ? "text-red-500" : "text-muted-foreground"}
                      aria-label={liked ? `Remove ${c.name} from shortlist` : `Like ${c.name}`}
                    >
                      <Heart className={cn("size-4", liked && "fill-current")} />
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      onClick={() => onToggleReject(c.name)}
                      className={rejected ? "text-foreground" : "text-muted-foreground"}
                      aria-label={rejected ? `Undo rejecting ${c.name}` : `Reject ${c.name}`}
                    >
                      <ThumbsDown className={cn("size-4", rejected && "fill-current")} />
                    </Button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}
    </section>
  );
}
