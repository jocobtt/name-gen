"use client";

import { FormState, NameCandidate } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Separator } from "@/components/ui/separator";
import { TagInput } from "@/components/TagInput";
import { Loader2, X } from "lucide-react";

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
  likedNames: string[];
  loading: boolean;
  onFormChange: (updates: Partial<FormState>) => void;
  onSubmit: () => void;
  onRemoveLiked: (name: string) => void;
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

export function NameForm({
  form,
  likedNames,
  loading,
  onFormChange,
  onSubmit,
  onRemoveLiked,
}: NameFormProps) {
  const genderOptions = [
    { value: "girl", label: "Girl" },
    { value: "boy", label: "Boy" },
    { value: "unisex", label: "Unisex" },
  ];

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        onSubmit();
      }}
      className="space-y-4"
    >
      {/* Baby */}
      <Section title="Baby">
        <Field label="Gender">
          <ToggleGroup
            options={genderOptions}
            value={form.gender}
            onChange={(v) => onFormChange({ gender: v || "girl" })}
          />
        </Field>
      </Section>

      {/* Parents */}
      <Section title="Parents">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div className="space-y-3">
            <Field label="Parent 1 Name">
              <Input
                value={form.name1}
                onChange={(e) => onFormChange({ name1: e.target.value })}
                placeholder="First name"
              />
            </Field>
            <Field label="Parent 1 Cultural Background" hint="e.g. Irish, Japanese, Nigerian">
              <Input
                value={form.background1}
                onChange={(e) => onFormChange({ background1: e.target.value })}
                placeholder="Cultural background"
              />
            </Field>
          </div>
          <div className="space-y-3">
            <Field label="Parent 2 Name">
              <Input
                value={form.name2}
                onChange={(e) => onFormChange({ name2: e.target.value })}
                placeholder="First name"
              />
            </Field>
            <Field label="Parent 2 Cultural Background" hint="e.g. Greek, Korean, Mexican">
              <Input
                value={form.background2}
                onChange={(e) => onFormChange({ background2: e.target.value })}
                placeholder="Cultural background"
              />
            </Field>
          </div>
        </div>
        <Field label="Baby's Last Name" hint="Used to check name flow and initials">
          <Input
            value={form.lastName}
            onChange={(e) => onFormChange({ lastName: e.target.value })}
            placeholder="Last name"
          />
        </Field>
      </Section>

      {/* Family */}
      <Section title="Family">
        <Field label="Siblings' Names" hint="Type a name and press Enter to add">
          <TagInput
            value={form.siblings}
            onChange={(siblings) => onFormChange({ siblings })}
            placeholder="Add sibling name..."
          />
        </Field>
        <Field label="Naming Traditions" hint="e.g. Always have a middle name, named after grandparents">
          <Input
            value={form.traditions}
            onChange={(e) => onFormChange({ traditions: e.target.value })}
            placeholder="Naming traditions"
          />
        </Field>
      </Section>

      {/* Preferences */}
      <Section title="Style Preferences">
        <Field label="Name Style">
          <ChipGroup
            options={STYLE_OPTIONS}
            value={form.styles}
            onChange={(styles) => onFormChange({ styles })}
          />
        </Field>
        <Field label="Name Length">
          <ToggleGroup
            options={LENGTH_OPTIONS}
            value={form.length}
            onChange={(length) => onFormChange({ length })}
          />
        </Field>
        <Field label="Preferred Starting Letter" hint="Optional — one letter only">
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

      {/* Names to Avoid */}
      <Section title="Names to Avoid">
        <Field label="Already ruled out" hint="Type a name and press Enter to add">
          <TagInput
            value={form.namesToAvoid}
            onChange={(namesToAvoid) => onFormChange({ namesToAvoid })}
            placeholder="Add name to avoid..."
          />
        </Field>
      </Section>

      {/* Shortlist */}
      {likedNames.length > 0 && (
        <div className="rounded-xl border border-primary/30 bg-primary/5 p-4 space-y-2">
          <p className="text-sm font-medium">Your Shortlist</p>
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
                  className="hover:opacity-70 transition-opacity"
                >
                  <X className="size-3" />
                </button>
              </span>
            ))}
          </div>
          <p className="text-xs text-muted-foreground">
            These names will influence the next generation.
          </p>
        </div>
      )}

      <div className="flex justify-center pt-2">
        <Button type="submit" size="lg" disabled={loading} className="min-w-40">
          {loading ? (
            <>
              <Loader2 className="size-4 animate-spin" />
              Generating…
            </>
          ) : (
            "Generate Name"
          )}
        </Button>
      </div>
    </form>
  );
}
