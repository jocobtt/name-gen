export interface SmartNameRequest {
  gender: string;
  name1?: string | null;
  name2?: string | null;
  background1?: string | null;
  background2?: string | null;
  last_name?: string | null;
  siblings: string[];
  traditions?: string | null;
  styles: string[];
  length?: string | null;
  starting_letter?: string | null;
  names_to_avoid: string[];
  liked_names: string[];
  session_id?: string | null;
}

export interface ScoreBreakdown {
  trend: number;
  length: number;
  letter: number;
  style: number;
  affinity?: number;
}

export interface NameCandidate {
  name: string;
  meaning: string;
  origin: string;
  uniqueness: number;
  nickname: string;
  score: number;
  score_breakdown?: ScoreBreakdown;
  why_this_name: string;
}

export interface SimilarName {
  name: string;
  sex: string;
  score: number;
  count: number;
}

export interface ProgressStep {
  message: string;
  detail: string;
}

export type StreamEvent =
  | { type: "progress"; message: string; detail: string }
  | { type: "result"; data: { candidates: NameCandidate[] } }
  | { type: "error"; message: string };

export interface TasteResponse {
  summary: string | null;
  liked_count: number;
  rejected_count: number;
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
}

export type RefineEvent =
  | { type: "progress"; message: string; detail: string }
  | { type: "result"; data: { reply: string; candidates: NameCandidate[] } }
  | { type: "error"; message: string };

export interface FormState {
  gender: string;
  name1: string;
  name2: string;
  background1: string;
  background2: string;
  lastName: string;
  siblings: string[];
  traditions: string;
  styles: string[];
  length: string;
  startingLetter: string;
  namesToAvoid: string[];
  rejectedNames: string[];
}

export const REJECT_REASONS = [
  { id: "too_common", label: "Too common" },
  { id: "too_unusual", label: "Too unusual" },
  { id: "dislike_sound", label: "Don't like the sound" },
  { id: "family_or_ex", label: "Family / ex" },
  { id: "meaning", label: "Meaning" },
  { id: "other", label: "Other" },
] as const;

export type RejectReason = (typeof REJECT_REASONS)[number]["id"];
