"use client";

import { useState } from "react";
import { FormState } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { TagInput } from "@/components/TagInput";
import { ChevronDown, Loader2 } from "lucide-react";

const STYLE_OPTIONS = [
  { value: "classic", label: "Classic" },
  { value: "modern", label: "Modern" },
  { value: "unique", label: "Unique" },
  { value: "nature", label: "Nature-Inspired" },
  { value: "international", label: "International" },
  { value: "traditional", label: "Traditional" },
  { value: "short_and_punchy", label: "Short & Punchy" },
  { value: "elegant", label: "Elegant" },
];

const LENGTH_OPTIONS = [
  { value: "short", label: "Short (1–2 syllables)" },
  { value: "medium", label: "Medium (2–3 syllables)" },
  { value: "long", label: "Long / Formal" },
];

interface NameFormProps {
  form: FormState;
  loading: boolean;
  submitLabel: string;
  onFormChange: (updates: Partial<FormState>) => void;
  onSubmit: () => void;
}

function ToggleGroup({
  options,
  value,
  onChange,
}: {
  options: { value: string; label: string }[];
  value: string;
  onChange: (v: string) => void;
}) {
  return (
    <div className="flex flex-wrap gap-2">
      {options.map((opt) => (
        <button
          key={opt.value}
          type="button"
          onClick={() => onChange(opt.value === value ? "" : opt.value)}
          className={`rounded-md border px-3 py-1.5 text-sm font-medium transition-colors ${
            value === opt.value
              ? "bg-primary text-primary-foreground border-primary"
              : "bg-background text-foreground border-border hover:bg-muted"
          }`}
        >
          {opt.label}
        </button>
      ))}
    </div>
  );
}

function ChipGroup({
  options,
  value,
  onChange,
}: {
  options: { value: string; label: string }[];
  value: string[];
  onChange: (v: string[]) => void;
}) {
  const toggle = (v: string) => {
    onChange(
      value.includes(v) ? value.filter((x) => x !== v) : [...value, v]
    );
  };

  return (
    <div className="flex flex-wrap gap-2">
      {options.map((opt) => (
        <button
          key={opt.value}
          type="button"
          onClick={() => toggle(opt.value)}
          className={`rounded-full border px-3 py-1 text-sm font-medium transition-colors ${
            value.includes(opt.value)
              ? "bg-primary text-primary-foreground border-primary"
              : "bg-background text-foreground border-border hover:bg-muted"
          }`}
        >
          {opt.label}
        </button>
      ))}
    </div>
  );
}

function Section({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <div className="rounded-xl border bg-card p-5 space-y-4">
      <h3 className="font-semibold text-base">{title}</h3>
      {children}
    </div>
  );
}

function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      <Label className="text-sm font-medium">{label}</Label>
      {children}
      {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
    </div>
  );
}

export function NameForm({ form, loading, submitLabel, onFormChange, onSubmit }: NameFormProps) {
  const genderOptions = [
    { value: "girl", label: "Girl" },
    { value: "boy", label: "Boy" },
    { value: "unisex", label: "Unisex" },
  ];

  // Everything beyond gender / last name / siblings is optional, so it starts tucked away —
  // unless saved answers already live there, in which case the user should see them.
  const hasAdvanced = Boolean(
    form.name1 || form.name2 || form.background1 || form.background2 || form.traditions ||
      form.styles.length || form.length || form.startingLetter || form.namesToAvoid.length
  );
  const [userToggled, setUserToggled] = useState<boolean | null>(null);
  const showMore = userToggled ?? hasAdvanced;

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        onSubmit();
      }}
      className="space-y-4"
    >
      <Section title="About the baby">
        <Field label="Gender">
          <ToggleGroup
            options={genderOptions}
            value={form.gender}
            onChange={(v) => onFormChange({ gender: v || "girl" })}
          />
        </Field>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label="Baby's last name" hint="Checks how the name flows and sounds">
            <Input
              value={form.lastName}
              onChange={(e) => onFormChange({ lastName: e.target.value })}
              placeholder="Last name"
            />
          </Field>
          <Field label="Siblings' names" hint="Press Enter to add — avoids similar-sounding names">
            <TagInput
              value={form.siblings}
              onChange={(siblings) => onFormChange({ siblings })}
              placeholder="Add sibling name…"
            />
          </Field>
        </div>
      </Section>

      <button
        type="button"
        onClick={() => setUserToggled(!showMore)}
        aria-expanded={showMore}
        className="mx-auto flex items-center gap-1.5 rounded-full border bg-card px-4 py-1.5 text-sm font-medium text-muted-foreground transition-colors hover:text-foreground"
      >
        {showMore ? "Fewer options" : "More options"}
        <span className="hidden text-xs font-normal sm:inline">
          — heritage, style, length, names to avoid
        </span>
        <ChevronDown className={`size-4 transition-transform ${showMore ? "rotate-180" : ""}`} />
      </button>

      {showMore && (
        <>
          <Section title="Parents & heritage">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="space-y-3">
                <Field label="Parent 1 name">
                  <Input
                    value={form.name1}
                    onChange={(e) => onFormChange({ name1: e.target.value })}
                    placeholder="First name"
                  />
                </Field>
                <Field label="Parent 1 background" hint="e.g. Irish, Japanese, Nigerian">
                  <Input
                    value={form.background1}
                    onChange={(e) => onFormChange({ background1: e.target.value })}
                    placeholder="Cultural background"
                  />
                </Field>
              </div>
              <div className="space-y-3">
                <Field label="Parent 2 name">
                  <Input
                    value={form.name2}
                    onChange={(e) => onFormChange({ name2: e.target.value })}
                    placeholder="First name"
                  />
                </Field>
                <Field label="Parent 2 background" hint="e.g. Greek, Korean, Mexican">
                  <Input
                    value={form.background2}
                    onChange={(e) => onFormChange({ background2: e.target.value })}
                    placeholder="Cultural background"
                  />
                </Field>
              </div>
            </div>
            <Field label="Naming traditions" hint="e.g. Always have a middle name, named after grandparents">
              <Input
                value={form.traditions}
                onChange={(e) => onFormChange({ traditions: e.target.value })}
                placeholder="Naming traditions"
              />
            </Field>
          </Section>

          <Section title="Style">
            <Field label="Name style">
              <ChipGroup
                options={STYLE_OPTIONS}
                value={form.styles}
                onChange={(styles) => onFormChange({ styles })}
              />
            </Field>
            <Field label="Name length">
              <ToggleGroup
                options={LENGTH_OPTIONS}
                value={form.length}
                onChange={(length) => onFormChange({ length })}
              />
            </Field>
            <Field label="Must start with" hint="Optional — one letter">
              <Input
                value={form.startingLetter}
                onChange={(e) =>
                  onFormChange({
                    startingLetter: e.target.value.replace(/[^a-zA-Z]/g, "").slice(0, 1).toUpperCase(),
                  })
                }
                placeholder="e.g. A"
                maxLength={1}
                className="max-w-20"
              />
            </Field>
          </Section>

          <Section title="Names to avoid">
            <Field label="Already ruled out" hint="Press Enter to add — these never appear">
              <TagInput
                value={form.namesToAvoid}
                onChange={(namesToAvoid) => onFormChange({ namesToAvoid })}
                placeholder="Add name to avoid…"
              />
            </Field>
          </Section>
        </>
      )}

      <div className="flex justify-center pt-2">
        <Button type="submit" size="lg" disabled={loading} className="min-w-40 shadow-lg shadow-primary/30">
          {loading ? (
            <>
              <Loader2 className="size-4 animate-spin" />
              Finding names…
            </>
          ) : (
            submitLabel
          )}
        </Button>
      </div>
    </form>
  );
}
