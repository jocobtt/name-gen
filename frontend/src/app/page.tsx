"use client";

import { useState, useCallback, useEffect, useRef } from "react";
import { Sparkles } from "lucide-react";
import { NameForm } from "@/components/NameForm";
import { SummaryBar } from "@/components/SummaryBar";
import { HowItWorks } from "@/components/HowItWorks";
import { ResultsPanel } from "@/components/ResultsPanel";
import { SidePanel } from "@/components/SidePanel";
import { SimilarNames } from "@/components/SimilarNames";
import { Alert, AlertDescription } from "@/components/ui/alert";
import {
  ChatMessage,
  FormState,
  NameCandidate,
  ProgressStep,
  RefineEvent,
  SimilarName,
  StreamEvent,
  TasteResponse,
  RejectReason,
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

/** Read a server-sent-event stream, calling onEvent for each parsed `data:` line. */
async function readEvents<T>(response: Response, onEvent: (event: T) => void): Promise<void> {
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
        onEvent(JSON.parse(line.slice(6)) as T);
      } catch {
        // ignore malformed chunks
      }
    }
  }
}

const getJson = (url: string) =>
  fetch(url).then((r) => r.json()).catch(() => ({}));

export default function Home() {
  const [form, setForm] = useState<FormState>(DEFAULT_FORM);
  const [likedNames, setLikedNames] = useState<string[]>([]);
  const [rejectedNames, setRejectedNames] = useState<string[]>([]);
  const sessionIdRef = useRef<string | null>(null);
  const [sessionReady, setSessionReady] = useState(false);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [progressSteps, setProgressSteps] = useState<ProgressStep[]>([]);
  const [candidates, setCandidates] = useState<NameCandidate[]>([]);
  const [seen, setSeen] = useState<NameCandidate[]>([]);
  const [started, setStarted] = useState(false);
  const [formOpen, setFormOpen] = useState(true);

  const [similarNames, setSimilarNames] = useState<SimilarName[]>([]);
  const [similarQuery, setSimilarQuery] = useState("");
  const [similarLoading, setSimilarLoading] = useState(false);

  const [chat, setChat] = useState<ChatMessage[]>([]);
  const [chatLoading, setChatLoading] = useState(false);
  const [chatStatus, setChatStatus] = useState("");
  const [taste, setTaste] = useState<string | null>(null);

  useEffect(() => {
    getOrCreateSessionId().then(async (sessionId) => {
      sessionIdRef.current = sessionId;
      const [likedRes, rejectedRes, prefsRes, shownRes] = await Promise.all([
        getJson(`/api/sessions/${sessionId}/liked-names`),
        getJson(`/api/sessions/${sessionId}/rejected-names`),
        getJson(`/api/sessions/${sessionId}/preferences`),
        getJson(`/api/sessions/${sessionId}/shown-names`),
      ]);
      setLikedNames(likedRes.liked_names ?? []);
      setRejectedNames(rejectedRes.rejected_names ?? []);
      const shown: NameCandidate[] = shownRes.shown ?? [];
      setSeen(shown);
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
      // A returning user lands on their results, not an empty form
      if (shown.length > 0 && prefsRes.preferences) {
        setStarted(true);
        setFormOpen(false);
      }
      setSessionReady(true);
    });
  }, []);

  // Keep the plain-language taste summary in step with likes / rejections
  useEffect(() => {
    const sessionId = sessionIdRef.current;
    if (!sessionReady || !sessionId) return;
    let cancelled = false;
    getJson(`/api/sessions/${sessionId}/taste`).then((t: Partial<TasteResponse>) => {
      if (!cancelled) setTaste(t.summary ?? null);
    });
    return () => {
      cancelled = true;
    };
  }, [sessionReady, likedNames, rejectedNames]);

  const updateForm = (updates: Partial<FormState>) => {
    setForm((prev) => ({ ...prev, ...updates }));
  };

  const rememberSeen = (names: NameCandidate[]) => {
    const fresh = new Set(names.map((c) => c.name));
    setSeen((prev) => [...names, ...prev.filter((p) => !fresh.has(p.name))]);
  };

  const toggleLike = useCallback(async (name: string) => {
    const sessionId = sessionIdRef.current;
    if (!sessionId) return;
    const isLiked = likedNames.includes(name);
    setLikedNames((prev) => (isLiked ? prev.filter((n) => n !== name) : [...prev, name]));
    await fetch(`/api/sessions/${sessionId}/liked-names/${encodeURIComponent(name)}`, {
      method: isLiked ? "DELETE" : "POST",
    }).catch(() => {});
  }, [likedNames]);

  const toggleReject = useCallback(async (name: string) => {
    const sessionId = sessionIdRef.current;
    if (!sessionId) return;
    const isRejected = rejectedNames.includes(name);
    setRejectedNames((prev) => (isRejected ? prev.filter((n) => n !== name) : [...prev, name]));
    await fetch(`/api/sessions/${sessionId}/rejected-names/${encodeURIComponent(name)}`, {
      method: isRejected ? "DELETE" : "POST",
    }).catch(() => {});
  }, [rejectedNames]);

  const rejectReason = useCallback(async (name: string, reason: RejectReason) => {
    const sessionId = sessionIdRef.current;
    if (!sessionId) return;
    await fetch(
      `/api/sessions/${sessionId}/rejected-names/${encodeURIComponent(name)}?reason=${reason}`,
      { method: "POST" }
    ).catch(() => {});
  }, []);

  const rateRound = useCallback(async (score: number) => {
    const sessionId = sessionIdRef.current;
    if (!sessionId) return;
    await fetch(`/api/sessions/${sessionId}/rating?score=${score}`, { method: "POST" }).catch(() => {});
  }, []);

  const generateName = useCallback(async () => {
    setLoading(true);
    setStarted(true);
    setFormOpen(false);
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
      await readEvents<StreamEvent>(response, (event) => {
        if (event.type === "progress") {
          setProgressSteps((prev) => [...prev, { message: event.message, detail: event.detail }]);
        } else if (event.type === "result") {
          setCandidates(event.data.candidates);
          rememberSeen(event.data.candidates);
        } else if (event.type === "error") {
          setError(event.message);
          setFormOpen(true); // let them adjust the parameters that caused it
        }
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong. Please try again.");
      setFormOpen(true);
    } finally {
      setLoading(false);
    }
  }, [form, likedNames]);

  const refine = useCallback(
    async (message: string) => {
      const sessionId = sessionIdRef.current;
      if (!sessionId) return;
      const history = chat;
      setChat((prev) => [...prev, { role: "user", content: message }]);
      setChatLoading(true);
      setChatStatus("");

      const reply = (content: string) =>
        setChat((prev) => [...prev, { role: "assistant", content }]);

      try {
        const response = await fetch("/api/refine_stream", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ session_id: sessionId, message, gender: form.gender, history }),
        });
        await readEvents<RefineEvent>(response, (event) => {
          if (event.type === "progress") {
            setChatStatus(event.detail ? `${event.message}: ${event.detail}` : event.message);
          } else if (event.type === "result") {
            reply(event.data.reply);
            if (event.data.candidates.length > 0) {
              setCandidates(event.data.candidates);
              rememberSeen(event.data.candidates);
            }
          } else if (event.type === "error") {
            reply(`Sorry — ${event.message}`);
          }
        });

        // The agent may have saved likes/rejections from the conversation
        const [likedRes, rejectedRes] = await Promise.all([
          getJson(`/api/sessions/${sessionId}/liked-names`),
          getJson(`/api/sessions/${sessionId}/rejected-names`),
        ]);
        if (likedRes.liked_names) setLikedNames(likedRes.liked_names);
        if (rejectedRes.rejected_names) setRejectedNames(rejectedRes.rejected_names);
      } catch (err) {
        reply(`Sorry — ${err instanceof Error ? err.message : "something went wrong."}`);
      } finally {
        setChatLoading(false);
        setChatStatus("");
      }
    },
    [chat, form.gender]
  );

  const findSimilar = useCallback(
    async (name: string) => {
      setSimilarLoading(true);
      setSimilarQuery(name);
      setSimilarNames([]);
      const sex = form.gender === "girl" ? "F" : form.gender === "boy" ? "M" : null;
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

  return (
    <main className="min-h-screen">
      <div className={`mx-auto px-4 py-10 ${started ? "max-w-6xl" : "max-w-2xl"}`}>
        <header className={`text-center ${started ? "mb-6" : "mb-8"}`}>
          {!started && (
            <span className="mb-4 inline-flex items-center gap-1.5 rounded-full border border-primary/20 bg-card px-3 py-1 text-xs font-medium text-primary shadow-sm">
              <Sparkles className="size-3.5" />
              Learns your taste as you go
            </span>
          )}
          <h1
            className={`bg-gradient-to-r from-primary to-chart-2 bg-clip-text font-bold tracking-tight text-transparent ${
              started ? "text-3xl" : "mb-2 text-5xl"
            }`}
          >
            Baby Name Generator
          </h1>
          {!started && (
            <p className="text-muted-foreground">
              Fill in as much or as little as you&apos;d like — more context means better names.
            </p>
          )}
        </header>

        {!started && <HowItWorks />}

        {started && (
          <div className="mb-4">
            <SummaryBar form={form} editing={formOpen} onEdit={() => setFormOpen((o) => !o)} />
          </div>
        )}

        {formOpen && (
          <div className={started ? "mx-auto mb-6 max-w-2xl" : ""}>
            <NameForm
              form={form}
              loading={loading}
              submitLabel={started ? "Update & find names" : "Find names"}
              onFormChange={updateForm}
              onSubmit={generateName}
            />
          </div>
        )}

        {error && (
          <Alert variant="destructive" className="mb-4">
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        )}

        {started && (
          <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
            <div className="min-w-0 space-y-4">
              <ResultsPanel
                current={candidates}
                seen={seen}
                likedNames={likedNames}
                rejectedNames={rejectedNames}
                loading={loading}
                progressSteps={progressSteps}
                onToggleLike={toggleLike}
                onToggleReject={toggleReject}
                onRejectReason={rejectReason}
                onRate={rateRound}
                onFindSimilar={findSimilar}
                onGenerate={generateName}
              />
              <SimilarNames names={similarNames} query={similarQuery} onExplore={findSimilar} />
              {similarLoading && (
                <p className="text-center text-xs text-muted-foreground">Finding similar names…</p>
              )}
            </div>
            <div className="lg:sticky lg:top-6 lg:max-h-[calc(100vh-3rem)] lg:self-start lg:overflow-y-auto">
              <SidePanel
                likedNames={likedNames}
                rejectedNames={rejectedNames}
                taste={taste}
                chat={chat}
                chatLoading={chatLoading}
                chatStatus={chatStatus}
                onRemoveLiked={toggleLike}
                onUndoReject={toggleReject}
                onSend={refine}
              />
            </div>
          </div>
        )}
      </div>
    </main>
  );
}
