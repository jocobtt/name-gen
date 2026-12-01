"use client";

import { Pencil } from "lucide-react";
import { FormState } from "@/lib/types";
import { Button } from "@/components/ui/button";

const STYLE_LABELS: Record<string, string> = {
  classic: "Classic",
  modern: "Modern",
  unique: "Unique",
  nature: "Nature-inspired",
  international: "International",
  traditional: "Traditional",
  short_and_punchy: "Short & punchy",
  elegant: "Elegant",
};

interface SummaryBarProps {
  form: FormState;
  onEdit: () => void;
  editing: boolean;
}

export function SummaryBar({ form, onEdit, editing }: SummaryBarProps) {
  const chips: string[] = [
    form.gender === "unisex" ? "Unisex" : form.gender === "boy" ? "Boy" : "Girl",
    form.lastName && `${form.lastName} family`,
    form.siblings.length > 0 && `Siblings: ${form.siblings.join(", ")}`,
    [form.background1, form.background2].filter(Boolean).join(" + "),
    ...form.styles.map((s) => STYLE_LABELS[s] ?? s),
    form.length && `${form.length[0].toUpperCase()}${form.length.slice(1)} length`,
    form.startingLetter && `Starts with ${form.startingLetter}`,
    form.namesToAvoid.length > 0 && `${form.namesToAvoid.length} avoided`,
  ].filter((c): c is string => Boolean(c));

  return (
    <div className="flex flex-wrap items-center gap-2 rounded-xl border bg-card p-3">
      <div className="flex min-w-0 flex-1 flex-wrap gap-1.5">
        {chips.map((c) => (
          <span key={c} className="rounded-full bg-secondary px-2.5 py-0.5 text-xs font-medium text-secondary-foreground">
            {c}
          </span>
        ))}
      </div>
      <Button variant="outline" size="sm" onClick={onEdit} aria-expanded={editing}>
        <Pencil className="size-3.5" />
        {editing ? "Hide details" : "Edit details"}
      </Button>
    </div>
  );
}
