"use client";

import { SimilarName } from "@/lib/types";

interface SimilarNamesProps {
  names: SimilarName[];
  query: string;
  onExplore: (name: string) => void;
}

export function SimilarNames({ names, query, onExplore }: SimilarNamesProps) {
  if (!names.length) return null;

  return (
    <div className="rounded-xl border bg-card p-4">
      <p className="text-sm font-medium mb-3">
        Names similar to <strong>{query}</strong>
      </p>
      <div className="flex flex-wrap gap-2">
        {names.map((n) => (
          <button
            key={`${n.name}-${n.sex}`}
            onClick={() => onExplore(n.name)}
            className="inline-flex items-center gap-1.5 rounded-full border bg-secondary px-3 py-1 text-sm font-medium text-secondary-foreground hover:bg-primary hover:text-primary-foreground transition-colors"
          >
            {n.name}
            <span className="text-xs opacity-60">
              {n.sex === "F" ? "Girl" : "Boy"}
            </span>
          </button>
        ))}
      </div>
      <p className="text-xs text-muted-foreground mt-2">
        Click any name to explore similar names from it.
      </p>
    </div>
  );
}
