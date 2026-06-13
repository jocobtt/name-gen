"use client";

import { Check, Loader2 } from "lucide-react";
import { ProgressStep } from "@/lib/types";

interface ProgressStepsProps {
  steps: ProgressStep[];
  loading: boolean;
}

export function ProgressSteps({ steps, loading }: ProgressStepsProps) {
  return (
    <div className="rounded-lg border bg-card p-4 space-y-2">
      <p className="text-sm font-medium text-muted-foreground mb-3">
        Analyzing your family context…
      </p>
      {steps.map((step, i) => (
        <div key={i} className="flex items-start gap-2.5">
          <div className="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full bg-primary text-primary-foreground">
            <Check className="size-3" />
          </div>
          <div className="leading-tight">
            <span className="text-sm">{step.message}</span>
            {step.detail && (
              <span className="text-xs text-muted-foreground ml-1.5">
                — {step.detail}
              </span>
            )}
          </div>
        </div>
      ))}
      {loading && (
        <div className="flex items-center gap-2.5">
          <div className="flex size-5 shrink-0 items-center justify-center">
            <Loader2 className="size-4 animate-spin text-muted-foreground" />
          </div>
          <span className="text-sm text-muted-foreground">Working…</span>
        </div>
      )}
    </div>
  );
}
