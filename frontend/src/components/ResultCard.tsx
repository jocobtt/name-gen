"use client";

import { Heart, RefreshCw, Sparkles, ThumbsDown } from "lucide-react";
import { NameCandidate } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import {
  Progress,
  ProgressLabel,
  ProgressValue,
} from "@/components/ui/progress";

const SCORE_LABELS: Record<string, string> = {
  trend: "Trend",
  length: "Length",
  letter: "Starting Letter",
  style: "Style",
  affinity: "Style Match",
};

interface ResultCardProps {
  candidate: NameCandidate;
  rank: number;
  isLiked: boolean;
  isRejected: boolean;
  loading: boolean;
  onToggleLike: (name: string) => void;
  onToggleReject: (name: string) => void;
  onFindSimilar: (name: string) => void;
  onGenerateAnother: () => void;
}

export function ResultCard({
  candidate,
  rank,
  isLiked,
  isRejected,
  loading,
  onToggleLike,
  onToggleReject,
  onFindSimilar,
  onGenerateAnother,
}: ResultCardProps) {
  const isTop = rank === 0;

  return (
    <div
      className={`rounded-xl border bg-card shadow-sm ${
        isTop ? "border-t-4 border-t-primary shadow-md" : ""
      }`}
    >
      {/* Header */}
      <div className="flex flex-col items-center gap-1 pt-6 pb-2 px-6">
        <Badge variant={isTop ? "default" : "outline"} className="mb-1">
          #{rank + 1}
        </Badge>
        <h2 className="text-4xl font-bold tracking-tight">{candidate.name}</h2>
        {candidate.nickname && (
          <p className="text-sm text-muted-foreground">
            Nickname: {candidate.nickname}
          </p>
        )}
      </div>

      {/* Score bar */}
      <div className="px-6 pb-2">
        <Progress value={candidate.score * 100}>
          <ProgressLabel>Fit Score</ProgressLabel>
          <ProgressValue />
        </Progress>
      </div>

      {/* Score breakdown */}
      {candidate.score_breakdown && (
        <div className="px-6 pb-4 space-y-1.5 opacity-80">
          {(Object.keys(SCORE_LABELS) as Array<keyof typeof SCORE_LABELS>).map(
            (key) => {
              const val = candidate.score_breakdown![key as keyof typeof candidate.score_breakdown] as number | undefined;
              if (val === undefined) return null;
              return (
                <div key={key} className="flex items-center gap-2">
                  <span className="w-24 text-xs text-muted-foreground">
                    {SCORE_LABELS[key]}
                  </span>
                  <div className="flex-1 h-1 rounded-full bg-muted overflow-hidden">
                    <div
                      className="h-full bg-primary/60 transition-all"
                      style={{ width: `${val * 100}%` }}
                    />
                  </div>
                  <span className="w-8 text-right text-xs text-muted-foreground">
                    {Math.round(val * 100)}%
                  </span>
                </div>
              );
            }
          )}
        </div>
      )}

      <Separator />

      {/* Details */}
      <div className="px-6 py-4 space-y-4">
        <div className="grid grid-cols-2 gap-4">
          <div>
            <p className="text-xs uppercase tracking-wider text-muted-foreground mb-1">
              Origin
            </p>
            <p className="text-sm">{candidate.origin}</p>
          </div>
          <div>
            <p className="text-xs uppercase tracking-wider text-muted-foreground mb-1">
              Uniqueness
            </p>
            <div className="flex gap-1">
              {Array.from({ length: 5 }, (_, i) => (
                <div
                  key={i}
                  className={`size-2.5 rounded-full ${
                    i < Math.round(candidate.uniqueness * 5)
                      ? "bg-primary"
                      : "bg-muted"
                  }`}
                />
              ))}
            </div>
          </div>
        </div>

        <div>
          <p className="text-xs uppercase tracking-wider text-muted-foreground mb-1">
            Meaning
          </p>
          <p className="text-sm">{candidate.meaning}</p>
        </div>

        <Separator />

        <div>
          <p className="text-xs uppercase tracking-wider text-muted-foreground mb-1">
            Why This Name
          </p>
          <p className="text-sm italic text-muted-foreground">
            {candidate.why_this_name}
          </p>
        </div>
      </div>

      {/* Actions */}
      <div className="flex justify-center gap-2 pb-5 px-6">
        <Button
          variant="ghost"
          size="icon"
          onClick={() => onToggleLike(candidate.name)}
          className={isLiked ? "text-red-500 hover:text-red-600" : ""}
          aria-label={isLiked ? "Unlike" : "Like"}
        >
          <Heart className={`size-5 ${isLiked ? "fill-current" : ""}`} />
        </Button>
        <Button
          variant="ghost"
          size="icon"
          onClick={() => onToggleReject(candidate.name)}
          className={isRejected ? "text-muted-foreground" : "text-muted-foreground/40 hover:text-muted-foreground"}
          aria-label={isRejected ? "Undo reject" : "Not for us"}
        >
          <ThumbsDown className={`size-5 ${isRejected ? "fill-current" : ""}`} />
        </Button>
        {isTop && (
          <>
            <Button
              variant="outline"
              size="sm"
              onClick={onGenerateAnother}
              disabled={loading}
            >
              <RefreshCw className="size-4" />
              Generate Another
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={() => onFindSimilar(candidate.name)}
              disabled={loading}
            >
              <Sparkles className="size-4" />
              Find Similar
            </Button>
          </>
        )}
      </div>
    </div>
  );
}
