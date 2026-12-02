import { Heart, MessageSquare, UserRound } from "lucide-react";

const STEPS = [
  { icon: UserRound, title: "Tell us about your family", body: "Only gender is required. Last name and siblings help avoid clashes." },
  { icon: Heart, title: "Like or skip the names", body: "Hearts teach the app your taste; skipped names never come back." },
  { icon: MessageSquare, title: "Refine and repeat", body: "Ask for “shorter” or “more like Eleanor”, or just find more names." },
];

export function HowItWorks() {
  return (
    <ol className="mb-8 grid gap-3 sm:grid-cols-3">
      {STEPS.map(({ icon: Icon, title, body }, i) => (
        <li key={title} className="rounded-xl border bg-card/80 p-4">
          <div className="mb-2 flex items-center gap-2 text-sm font-semibold">
            <span className="flex size-6 items-center justify-center rounded-full bg-primary/10 text-primary">
              <Icon className="size-3.5" />
            </span>
            {i + 1}. {title}
          </div>
          <p className="text-xs text-muted-foreground">{body}</p>
        </li>
      ))}
    </ol>
  );
}
