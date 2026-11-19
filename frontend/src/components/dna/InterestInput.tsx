import { Mic, Sparkles, Square } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { useDnaText } from "@/lib/queries";
import { useSpeechInput } from "@/lib/speech";
import type { DnaTextResult } from "@/lib/types";

interface Props {
  submitLabel?: string;
  onResult?: (r: DnaTextResult) => void;
  onError?: (e: Error) => void;
}

/**
 * "Tell your AI guide what you want to focus on": type or speak (browser speech fills the box, decision #88), then
 * the AI model extracts interests (`/dna/text`). Used by Trip DNA and by the first-run "What are you into?" step.
 */
export function InterestInput({ submitLabel = "Update DNA", onResult, onError }: Props) {
  const dna = useDnaText();
  const [text, setText] = useState("");
  const voice = useSpeechInput(setText); // dictation fills the box; the user reviews it and presses the button

  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!text.trim()) return;
    voice.stop();
    dna.mutate(text.trim(), {
      onSuccess: (r) => {
        setText("");
        onResult?.(r);
      },
      onError: (err) => onError?.(err),
    });
  }

  return (
    <form onSubmit={submit} className="space-y-3">
      <div className="relative">
        <textarea value={text} onChange={(e) => setText(e.target.value)} rows={3} aria-label="Tell your AI guide what you want to focus on"
          placeholder={voice.listening ? "Listening… say what you're into" : "Tell your AI guide what you want to focus on…"}
          className={`w-full resize-none rounded-3xl border border-border bg-background px-5 py-4 text-sm outline-none focus:ring-2 focus:ring-primary/30 ${voice.supported ? "pr-16" : ""}`} />
        {voice.supported && (
          <button type="button" onClick={() => (voice.listening ? voice.stop() : voice.start(text))}
            aria-label={voice.listening ? "Stop voice input" : "Speak instead of typing"} aria-pressed={voice.listening}
            className={`absolute bottom-3 right-3 grid size-10 place-items-center rounded-full transition ${voice.listening ? "animate-pulse bg-primary text-primary-foreground" : "bg-primary/10 text-primary hover:bg-primary/20"}`}>
            {voice.listening ? <Square className="size-4" aria-hidden /> : <Mic className="size-5" aria-hidden />}
          </button>
        )}
      </div>
      {voice.listening && <p className="text-xs text-muted-foreground" role="status">Listening… tap ■ when you're done, then check the text.</p>}
      {voice.error && <p className="text-xs text-destructive" role="alert">{voice.error}</p>}
      <Button type="submit" className="h-12 w-full rounded-2xl text-base" disabled={dna.isPending || !text.trim()}>
        <Sparkles aria-hidden /> {dna.isPending ? "Reading…" : submitLabel}
      </Button>
    </form>
  );
}
