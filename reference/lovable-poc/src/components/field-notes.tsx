import { useEffect, useRef, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { BookOpen, Check, ChevronDown, Loader2, Mic, Send, ThumbsUp, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { fieldNotesForQuest, GUIDE_DELAY_MS, prependGuideNote, type FieldNote } from "@/lib/field-notes";
import { ASSASSIN_ID, type Quest } from "@/lib/quest-state";

const categoryStyles = {
  Lore: { border: "border-l-note-lore", label: "text-note-lore" },
  Survival: { border: "border-l-note-survival", label: "text-note-survival" },
  Hint: { border: "border-l-note-hint", label: "text-note-hint" },
};

export function FieldNotes({ quest }: { quest: Quest }) {
  const [open, setOpen] = useState(false);
  const [notes, setNotes] = useState<FieldNote[]>(() => fieldNotesForQuest(quest.id));
  const [expanded, setExpanded] = useState<string | null>(null);
  const [helpful, setHelpful] = useState<string[]>([]);
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => () => { if (timer.current !== null) clearTimeout(timer.current); }, []);

  const askGuide = () => {
    if (!question.trim() || loading || quest.id !== ASSASSIN_ID) return;
    setLoading(true);
    timer.current = setTimeout(() => {
      setNotes((current) => prependGuideNote(current, quest.id));
      setExpanded("vault");
      setQuestion("");
      setLoading(false);
      timer.current = null;
    }, GUIDE_DELAY_MS);
  };

  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Trigger asChild>
        <Button variant="outline" size="icon" aria-label="Field Notes" title="Field Notes" className="glass absolute right-3 top-3 h-11 w-11 rounded-full border-primary/25 text-primary shadow-soft"><BookOpen /></Button>
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-y-0 left-1/2 z-50 w-full max-w-md -translate-x-1/2 bg-foreground/20 backdrop-blur-sm" />
        <Dialog.Content aria-describedby={undefined} className="glass fixed bottom-0 left-1/2 z-50 flex max-h-[85dvh] w-full max-w-md -translate-x-1/2 flex-col overflow-hidden rounded-t-3xl border border-border/60 shadow-soft outline-none data-[state=open]:animate-in data-[state=open]:slide-in-from-bottom-8 motion-reduce:animate-none">
          <header className="shrink-0 border-b border-border/60 px-6 pb-5 pt-3">
            <div className="mx-auto mb-5 h-1 w-10 rounded-full bg-primary/20" />
            <div className="flex items-center justify-between gap-3">
              <BookOpen size={20} className="shrink-0 text-primary" />
              <Dialog.Title className="flex-1 text-lg font-semibold text-foreground">Field Notes &amp; Intel</Dialog.Title>
              <Dialog.Close asChild><Button variant="ghost" size="icon" aria-label="Close Field Notes" className="h-9 w-9 shrink-0 rounded-full text-muted-foreground"><X /></Button></Dialog.Close>
            </div>
            <p className="mt-2 text-xs text-muted-foreground">{quest.title}</p>
          </header>
          <div className="min-h-0 overflow-y-auto px-6 py-5" aria-busy={loading}>
            <div className="space-y-3">
              {notes.map((note) => (
                <article key={note.id} className={`overflow-hidden rounded-2xl border border-border/60 border-l-4 ${categoryStyles[note.type].border} bg-card/60`}>
                  <h3><Button variant="ghost" aria-expanded={expanded === note.id} aria-controls={`field-note-${note.id}`} onClick={() => setExpanded((current) => current === note.id ? null : note.id)} className="h-auto w-full justify-between gap-3 whitespace-normal rounded-none p-4 text-left hover:bg-primary/5">
                    <span className="min-w-0"><span className={`mb-1 block text-[10px] font-semibold uppercase tracking-[0.15em] ${categoryStyles[note.type].label}`}>{note.type}</span><span className="block text-sm font-semibold leading-snug text-foreground">{note.title}</span></span>
                    <ChevronDown size={16} className={`shrink-0 text-primary transition-transform motion-reduce:transition-none ${expanded === note.id ? "rotate-180" : ""}`} />
                  </Button></h3>
                  {expanded === note.id && <div id={`field-note-${note.id}`} className="px-4 pb-4">
                    <p className="text-sm leading-relaxed text-muted-foreground">{note.content}</p>
                    <Button variant="outline" size="sm" aria-pressed={helpful.includes(note.id)} onClick={() => setHelpful((current) => current.includes(note.id) ? current.filter((id) => id !== note.id) : [...current, note.id])} className={`mt-3 h-8 rounded-full border-primary/20 px-3 text-xs text-primary ${helpful.includes(note.id) ? "bg-primary/10" : "bg-transparent"}`}><ThumbsUp size={13} />Helpful{helpful.includes(note.id) && <Check size={13} />}</Button>
                  </div>}
                </article>
              ))}
              {notes.length === 0 && <p className="py-4 text-sm text-muted-foreground">No field notes for this mission yet.</p>}
            </div>
          </div>
          <form onSubmit={(event) => { event.preventDefault(); askGuide(); }} className="shrink-0 border-t border-border/60 bg-card/60 px-5 pb-[max(20px,env(safe-area-inset-bottom))] pt-4">
            {loading && <p role="status" className="mb-3 flex items-center gap-2 text-xs text-primary"><Loader2 size={14} className="animate-spin motion-reduce:animate-none" />Consulting your guide…</p>}
            <div className="flex items-center gap-2 rounded-2xl border border-border bg-background p-2">
              <input value={question} onChange={(event) => setQuestion(event.target.value)} disabled={loading || quest.id !== ASSASSIN_ID} aria-label="Ask your guide about this spot" placeholder="Ask your guide about this spot..." className="min-w-0 flex-1 bg-transparent px-1 py-2 text-xs text-foreground outline-none focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-60" />
              <Button type="button" variant="ghost" size="icon" aria-label="Speak guide question" title="Speak guide question" disabled={loading || quest.id !== ASSASSIN_ID} onClick={() => setQuestion("Were the Medici hiding any secrets like the vault in AC2?")} className="h-8 w-8 shrink-0 rounded-full text-primary"><Mic size={16} /></Button>
              <Button type="submit" size="icon" aria-label="Send guide question" title="Send guide question" disabled={loading || !question.trim() || quest.id !== ASSASSIN_ID} className="h-9 w-9 shrink-0 rounded-full">{loading ? <Loader2 className="animate-spin motion-reduce:animate-none" /> : <Send size={16} />}</Button>
            </div>
          </form>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}