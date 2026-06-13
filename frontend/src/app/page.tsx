"use client";

import { useState, useCallback, useEffect, useRef } from "react";
import { NameForm } from "@/components/NameForm";
import { ResultCard } from "@/components/ResultCard";
import { ProgressSteps } from "@/components/ProgressSteps";
import { SimilarNames } from "@/components/SimilarNames";
import { Alert, AlertDescription } from "@/components/ui/alert";
import {
  FormState,
  NameCandidate,
  ProgressStep,
  SimilarName,
  StreamEvent,
} from "@/lib/types";

const DEFAULT_FORM: FormState = {
  gender: "girl",
  name1: "",
  name2: "",
  background1: "",
  background2: "",
  lastName: "",
  siblings: [],
  traditions: "",
  styles: [],
  length: "",
  startingLetter: "",
  namesToAvoid: [],
  rejectedNames: [],
};

async function getOrCreateSessionId(): Promise<string> {
  const stored = localStorage.getItem("sessionId");
  if (stored) return stored;
  const res = await fetch("/api/sessions", { method: "POST" });
  const data = await res.json();
  localStorage.setItem("sessionId", data.session_id);
  return data.session_id;
}

export default function Home() {
  const [form, setForm] = useState<FormState>(DEFAULT_FORM);
  const [likedNames, setLikedNames] = useState<string[]>([]);
  const [rejectedNames, setRejectedNames] = useState<string[]>([]);
  const sessionIdRef = useRef<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [progressSteps, setProgressSteps] = useState<ProgressStep[]>([]);
  const [candidates, setCandidates] = useState<NameCandidate[]>([]);
  const [similarNames, setSimilarNames] = useState<SimilarName[]>([]);
  const [similarQuery, setSimilarQuery] = useState("");
  const [similarLoading, setSimilarLoading] = useState(false);

  useEffect(() => {
    getOrCreateSessionId().then(async (sessionId) => {
      sessionIdRef.current = sessionId;
      const [likedRes, rejectedRes, prefsRes] = await Promise.all([
        fetch(`/api/sessions/${sessionId}/liked-names`).then((r) => r.json()).catch(() => ({})),
        fetch(`/api/sessions/${sessionId}/rejected-names`).then((r) => r.json()).catch(() => ({})),
        fetch(`/api/sessions/${sessionId}/preferences`).then((r) => r.json()).catch(() => ({})),
      ]);
      setLikedNames(likedRes.liked_names ?? []);
      setRejectedNames(rejectedRes.rejected_names ?? []);
      if (prefsRes.preferences) {
        const p = prefsRes.preferences;
        setForm((prev) => ({
          ...prev,
          gender: p.gender ?? prev.gender,
          name1: p.name1 ?? prev.name1,
          name2: p.name2 ?? prev.name2,
          background1: p.background1 ?? prev.background1,
          background2: p.background2 ?? prev.background2,
          lastName: p.last_name ?? prev.lastName,
          siblings: p.siblings ?? prev.siblings,
          traditions: p.traditions ?? prev.traditions,
          styles: p.styles ?? prev.styles,
          length: p.length ?? prev.length,
          startingLetter: p.starting_letter ?? prev.startingLetter,
          namesToAvoid: p.names_to_avoid ?? prev.namesToAvoid,
        }));
      }
    });
  }, []);

  const updateForm = (updates: Partial<FormState>) => {
    setForm((prev) => ({ ...prev, ...updates }));
  };

  const toggleLike = useCallback(async (name: string) => {
    const sessionId = sessionIdRef.current;
    if (!sessionId) return;
    const isLiked = likedNames.includes(name);
    setLikedNames((prev) =>
      isLiked ? prev.filter((n) => n !== name) : [...prev, name]
    );
    await fetch(
      `/api/sessions/${sessionId}/liked-names/${encodeURIComponent(name)}`,
      { method: isLiked ? "DELETE" : "POST" }
    ).catch(() => {});
  }, [likedNames]);

  const toggleReject = useCallback(async (name: string) => {
    const sessionId = sessionIdRef.current;
    if (!sessionId) return;
    const isRejected = rejectedNames.includes(name);
    setRejectedNames((prev) =>
      isRejected ? prev.filter((n) => n !== name) : [...prev, name]
    );
    await fetch(
      `/api/sessions/${sessionId}/rejected-names/${encodeURIComponent(name)}`,
      { method: isRejected ? "DELETE" : "POST" }
    ).catch(() => {});
  }, [rejectedNames]);

  const generateName = useCallback(async () => {
    setLoading(true);
    setError(null);
    setProgressSteps([]);
    setCandidates([]);
    setSimilarNames([]);

    const payload = {
      gender: form.gender,
      name1: form.name1 || null,
      name2: form.name2 || null,
      background1: form.background1 || null,
      background2: form.background2 || null,
      last_name: form.lastName || null,
      siblings: form.siblings,
      traditions: form.traditions || null,
      styles: form.styles,
      length: form.length || null,
      starting_letter: form.startingLetter || null,
      names_to_avoid: form.namesToAvoid,
      liked_names: likedNames,
      session_id: sessionIdRef.current,
    };

    try {
      const response = await fetch("/api/smart_generator_stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      if (!response.ok || !response.body) {
        throw new Error(`Request failed: ${response.statusText}`);
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() ?? "";

        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          try {
            const event = JSON.parse(line.slice(6)) as StreamEvent;
            if (event.type === "progress") {
              setProgressSteps((prev) => [
                ...prev,
                { message: event.message, detail: event.detail },
              ]);
            } else if (event.type === "result") {
              setCandidates(event.data.candidates);
              setLoading(false);
            } else if (event.type === "error") {
              setError(event.message);
              setLoading(false);
            }
          } catch {
            // ignore malformed chunks
          }
        }
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Something went wrong. Please try again."
      );
    } finally {
      setLoading(false);
    }
  }, [form, likedNames]);

  const findSimilar = useCallback(
    async (name: string) => {
      setSimilarLoading(true);
      setSimilarQuery(name);
      setSimilarNames([]);
      const sex =
        form.gender === "girl" ? "F" : form.gender === "boy" ? "M" : null;
      try {
        const response = await fetch("/api/similar_names", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ query_name: name, sex, top_k: 10 }),
        });
        const data = await response.json();
        setSimilarNames(data.results ?? []);
      } catch {
        // silently fail
      } finally {
        setSimilarLoading(false);
      }
    },
    [form.gender]
  );

  const showProgress = loading || progressSteps.length > 0;

  return (
    <main className="min-h-screen bg-background">
      <div className="mx-auto max-w-2xl px-4 py-12">
        <div className="mb-10 text-center">
          <h1 className="text-4xl font-bold tracking-tight mb-2">
            Baby Name Generator
          </h1>
          <p className="text-muted-foreground">
            Fill in as much or as little as you&apos;d like — more context means better names.
          </p>
        </div>

        <NameForm
          form={form}
          likedNames={likedNames}
          loading={loading}
          onFormChange={updateForm}
          onSubmit={generateName}
          onRemoveLiked={toggleLike}
        />

        {showProgress && (
          <div className="mt-8">
            <ProgressSteps steps={progressSteps} loading={loading} />
          </div>
        )}

        {error && (
          <Alert variant="destructive" className="mt-6">
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        )}

        {candidates.length > 0 && (
          <div className="mt-8 space-y-4">
            {candidates.map((candidate, i) => (
              <ResultCard
                key={candidate.name}
                candidate={candidate}
                rank={i}
                isLiked={likedNames.includes(candidate.name)}
                isRejected={rejectedNames.includes(candidate.name)}
                loading={loading || similarLoading}
                onToggleLike={toggleLike}
                onToggleReject={toggleReject}
                onFindSimilar={findSimilar}
                onGenerateAnother={generateName}
              />
            ))}

            <SimilarNames
              names={similarNames}
              query={similarQuery}
              onExplore={findSimilar}
            />
          </div>
        )}
      </div>
    </main>
  );
}
