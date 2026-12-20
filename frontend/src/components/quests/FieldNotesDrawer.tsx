import { BookOpen, ChevronDown, Send, ThumbsUp } from "lucide-react";
import { useState } from "react";
import { Sheet } from "@/components/ui/sheet";
import { useAsk, useHelpful } from "@/lib/queries";
import { isEnglish, languageName } from "@/lib/speak";
import type { Candidate, FieldNote, NoteType } from "@/lib/types";

const COLOR: Record<NoteType, string> = {
  LORE: "border-l-note-lore text-note-lore",
  HINT: "border-l-note-hint text-note-hint",
  SURVIVAL: "border-l-note-survival text-note-survival",
};

/** Labels of the phrase box by the note's language; notes written before it have no tag: Mandarin. */
const PHRASE_LABELS: Record<string, { script: string; romanised: string }> = {
  "zh-Hant": { script: "中文", romanised: "pinyin" },
  "zh-Hans": { script: "中文", romanised: "pinyin" },
  "zh-HK": { script: "中文", romanised: "jyutping" },
  ja: { script: "日本語", romanised: "romaji" },
};

function phraseLabels(lang: string | null | undefined) {
  return PHRASE_LABELS[lang ?? "zh-Hant"] ?? { script: languageName(lang!), romanised: "say it" };
}

interface Props {
  candidate: Candidate | null;
  extraNotes: FieldNote[];
  onOpenChange: (open: boolean) => void;
}

/** Field Notes & Intel: colour-coded notes (single-open accordion), 👍 Helpful, "Ask your guide". No mic (planned). */
export function FieldNotesDrawer({ candidate, extraNotes, onOpenChange }: Props) {
  const [openKey, setOpenKey] = useState<string | null>(null);
  const [liked, setLiked] = useState<Set<string>>(new Set());
  const [question, setQuestion] = useState("");
  const ask = useAsk();
  const helpful = useHelpful();
  const notes = candidate ? [...(candidate.field_notes ?? []), ...extraNotes] : [];

  function submit(e: React.FormEvent) {
    e.preventDefault();
    const q = question.trim();
    if (!q || !candidate) return;
    ask.mutate({ quest_id: candidate.quest_id, question: q }, { onSuccess: () => setQuestion("") });
  }

  return (
    <Sheet open={candidate != null} onOpenChange={onOpenChange} title="Field Notes & Intel" description={candidate?.title}>
      <div className="space-y-2">
        {notes.map((n, i) => {
          const k = `${i}:${n.title}`;
          const open = openKey === k;
          return (
            <div key={k} className={`rounded-2xl border border-border/60 border-l-4 bg-card ${COLOR[n.type]}`}>
              <button type="button" aria-expanded={open} onClick={() => setOpenKey(open ? null : k)} className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left">
                <span>
                  <span className="block text-[11px] font-semibold uppercase tracking-[0.14em]">{n.type}</span>
                  <span className="block font-semibold text-foreground">{n.title}</span>
                </span>
                <ChevronDown className={`size-4 transition-transform ${open ? "rotate-180" : ""}`} aria-hidden />
              </button>
              {open && (
                <div className="space-y-3 px-4 pb-4 text-sm text-muted-foreground">
                  <p>{n.text}</p>
                  {(n.source_ids ?? []).length > 0 && (
                    <p className="text-[11px]" data-testid="note-sources">
                      Source:{" "}
                      {(n.source_ids ?? []).map((id) => candidate?.sources?.find((s) => s.id === id)).filter(Boolean).map((s, i) => (
                        <span key={s!.id}>{i > 0 && ", "}<a href={s!.url} target="_blank" rel="noreferrer" className="text-primary underline-offset-2 hover:underline">{s!.title}</a></span>
                      ))}
                    </p>
                  )}
                  {n.phrase_zh && !isEnglish(n.phrase_lang) && (
                    <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 rounded-xl bg-muted/60 px-3 py-2 text-xs" data-testid="phrase">
                      <dt className="text-muted-foreground">{phraseLabels(n.phrase_lang).script}</dt>
                      <dd lang={n.phrase_lang ?? "zh-Hant"} dir="auto" className="text-base text-foreground">{n.phrase_zh}</dd>
                      <dt className="text-muted-foreground">{phraseLabels(n.phrase_lang).romanised}</dt><dd>{n.phrase_pinyin}</dd>
                      <dt className="text-muted-foreground">means</dt><dd>{n.phrase_en}</dd>
                    </dl>
                  )}
                  <button
                    type="button" aria-pressed={liked.has(k)}
                    disabled={liked.has(k)}
                    onClick={() => {
                      setLiked(new Set(liked).add(k));
                      helpful.mutate({ category: n.type, quest_id: candidate?.quest_id });
                    }}
                    className="inline-flex items-center gap-1.5 rounded-full border border-primary/25 px-3 py-1.5 text-xs font-medium text-primary disabled:bg-primary/10"
                  >
                    <ThumbsUp className="size-3.5" aria-hidden /> {liked.has(k) ? "Thanks!" : "Helpful"}
                  </button>
                </div>
              )}
            </div>
          );
        })}
        {notes.length === 0 && <p className="text-sm text-muted-foreground"><BookOpen className="mr-1 inline size-4" aria-hidden />No notes yet. Open “Story &amp; mission” on the card, or ask your guide below.</p>}
      </div>
      {notes.length > 0 && (
        <p className="mt-3 text-[11px] text-muted-foreground" data-testid="notes-ai-written">
          All notes are written by the AI guide. They avoid exact hours and prices on purpose; check details locally.
        </p>
      )}
      <form onSubmit={submit} className="mt-4 flex items-center gap-2 rounded-full border border-border bg-background py-1.5 pl-4 pr-1.5">
        <input
          value={question} onChange={(e) => setQuestion(e.target.value)} aria-label="Ask your guide"
          placeholder="Ask your guide about this spot…" disabled={ask.isPending}
          className="min-w-0 flex-1 bg-transparent text-sm outline-none"
        />
        <button type="submit" aria-label="Send question" disabled={!question.trim() || ask.isPending}
          className="grid size-10 place-items-center rounded-full bg-primary text-primary-foreground disabled:opacity-50">
          <Send className="size-4" aria-hidden />
        </button>
      </form>
      {ask.isPending && <p className="mt-2 text-xs text-muted-foreground">Consulting your guide…</p>}
      {ask.isError && <p role="alert" className="mt-2 text-xs text-destructive">{ask.error.message}</p>}
    </Sheet>
  );
}
