import { useCallback, useEffect, useRef, useState } from "react";

/**
 * Voice input through the browser's own speech recognition (Web Speech API). No backend call and no key:
 * Chrome/Edge send the audio to the browser vendor's speech service, Safari may run it on the device. Firefox has
 * no support, so `supported` is false there and the mic button is hidden. Decision #88.
 */

interface RecognitionResult {
  isFinal: boolean;
  0: { transcript: string };
}

interface RecognitionEvent {
  results: ArrayLike<RecognitionResult>;
}

interface Recognition {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((e: RecognitionEvent) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
}

type RecognitionCtor = new () => Recognition;

export function getRecognitionCtor(): RecognitionCtor | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as { SpeechRecognition?: RecognitionCtor; webkitSpeechRecognition?: RecognitionCtor };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

const ERRORS: Record<string, string> = {
  "not-allowed": "Microphone access is blocked. Allow it in the browser's site settings to use voice.",
  "service-not-allowed": "Microphone access is blocked. Allow it in the browser's site settings to use voice.",
  "no-speech": "I didn't hear anything. Tap the mic and try again.",
  "audio-capture": "No microphone was found.",
  network: "Voice input needs an internet connection in this browser.",
};

/** Joins the text that was in the box before speaking with what was said so far. */
export function joinSpoken(base: string, spoken: string): string {
  const s = spoken.trim();
  if (!s) return base;
  const b = base.trimEnd();
  return b ? `${b} ${s}` : s;
}

/**
 * Live dictation into a text field. `start(base)` keeps `base` (the current text) and appends what the user says;
 * `onText` gets the whole new value on every partial result, so the user sees the words appear and can edit them.
 */
export function useSpeechInput(onText: (text: string) => void, lang = "en-US") {
  const supported = getRecognitionCtor() !== null;
  const [listening, setListening] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const rec = useRef<Recognition | null>(null);
  const onTextRef = useRef(onText);
  useEffect(() => {
    onTextRef.current = onText;
  }, [onText]);

  const stop = useCallback(() => rec.current?.stop(), []);

  const start = useCallback((base: string) => {
    const Ctor = getRecognitionCtor();
    if (!Ctor) return;
    rec.current?.abort();
    const r = new Ctor();
    r.lang = lang;
    r.continuous = true; // keep listening through short pauses; the user taps again to stop
    r.interimResults = true; // show words while they are being recognised
    r.onresult = (e) => {
      let spoken = "";
      for (let i = 0; i < e.results.length; i++) spoken += e.results[i][0].transcript;
      onTextRef.current(joinSpoken(base, spoken));
    };
    r.onerror = (e) => {
      if (e.error !== "aborted") setError(ERRORS[e.error] ?? "Voice input stopped. Please try again or type instead.");
    };
    r.onend = () => {
      setListening(false);
      if (rec.current === r) rec.current = null;
    };
    rec.current = r;
    setError(null);
    try {
      r.start();
      setListening(true);
    } catch {
      setError("Voice input could not start. Please try again or type instead.");
    }
  }, [lang]);

  useEffect(() => () => rec.current?.abort(), []);

  return { supported, listening, error, start, stop };
}
