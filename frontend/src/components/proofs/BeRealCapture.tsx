import { Camera, ImagePlus, RotateCcw, Send } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Sheet } from "@/components/ui/sheet";
import { cameraSupported, fileToDataUrl, grabFrame, openCamera, stopStream } from "@/lib/camera";
import { splitPrompt } from "@/lib/photoPrompt";
import { BeRealPhoto } from "./BeRealPhoto";

/** Seconds between the back shot and the automatic selfie (BeReal's "smile!" moment). */
export const SELFIE_COUNTDOWN = 3;

type Phase = "back" | "front" | "review" | "fallback";

interface Props {
  open: boolean;
  step: string;
  /** The step's BeReal prompt (AI-written or code fallback, DECISIONS #120): what to shoot, then the selfie cue. */
  prompt?: string | null;
  busy?: boolean;
  onSubmit: (back: string, front: string | null) => void;
  onOpenChange: (open: boolean) => void;
}

/**
 * BeReal-style proof of one mission step. The back camera takes the scene; then the front camera fires on its own after a
 * short countdown; the traveller reviews both and posts. Without a usable camera (no permission, an old browser, a
 * desktop without camera) the sheet asks for files instead: the photo is required, the selfie optional.
 */
export function BeRealCapture({ open, step, prompt, busy, onSubmit, onOpenChange }: Props) {
  const cue = splitPrompt(prompt);
  const [phase, setPhase] = useState<Phase>(() => (cameraSupported() ? "back" : "fallback"));
  const [back, setBack] = useState<string | null>(null);
  const [front, setFront] = useState<string | null>(null);
  const [countdown, setCountdown] = useState(SELFIE_COUNTDOWN);
  const [ready, setReady] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const streamRef = useRef<MediaStream | null>(null);

  // the live camera of the current phase; stopped when the phase changes or the sheet closes
  useEffect(() => {
    if (!open || (phase !== "back" && phase !== "front")) return;
    let cancelled = false;
    openCamera(phase === "back" ? "environment" : "user")
      .then(async (s) => {
        if (cancelled) return stopStream(s);
        streamRef.current = s;
        const v = videoRef.current;
        if (v) {
          v.srcObject = s;
          await v.play().catch(() => undefined);
        }
        if (!cancelled) setReady(true);
      })
      .catch(() => {
        if (cancelled) return;
        if (phase === "back") {
          setNotice("The camera is not available here. Take or pick a photo instead.");
          setPhase("fallback");
        } else {
          setPhase("review"); // no front camera: the back photo alone is the proof
        }
      });
    return () => {
      cancelled = true;
      stopStream(streamRef.current);
      streamRef.current = null;
    };
  }, [open, phase]);

  // the selfie fires on its own once the front camera shows a picture
  useEffect(() => {
    if (phase !== "front" || !ready) return;
    const id = window.setInterval(() => setCountdown((n) => n - 1), 1000);
    return () => window.clearInterval(id);
  }, [phase, ready]);
  useEffect(() => {
    if (phase !== "front" || !ready || countdown > 0) return;
    try {
      if (videoRef.current) setFront(grabFrame(videoRef.current, true));
    } catch {
      /* keep the back photo alone */
    }
    setPhase("review");
  }, [phase, ready, countdown]);

  function shoot() {
    if (!videoRef.current) return;
    try {
      setBack(grabFrame(videoRef.current));
      setReady(false); // until the front camera shows a picture
      setCountdown(SELFIE_COUNTDOWN);
      setPhase("front");
    } catch (e) {
      setNotice((e as Error).message);
    }
  }

  function retake() {
    setBack(null);
    setFront(null);
    setReady(false);
    setPhase(cameraSupported() && !notice ? "back" : "fallback");
  }

  async function pick(file: File | undefined, side: "back" | "front") {
    if (!file) return;
    try {
      const url = await fileToDataUrl(file);
      if (side === "back") setBack(url);
      else setFront(url);
    } catch (e) {
      setNotice((e as Error).message);
    }
  }

  const live = phase === "back" || phase === "front";
  return (
    <Sheet open={open} onOpenChange={onOpenChange} title="Prove it!" description={step}>
      <div className="flex flex-col gap-4">
        <p className="-mt-1 rounded-2xl border-2 border-foreground/85 bg-accent px-4 py-3 font-display text-lg font-bold leading-snug text-accent-foreground shadow-sticker-sm" data-testid="photo-prompt">
          <span aria-hidden>📸 </span>{cue.scene}
          <span className="mt-0.5 block text-sm font-semibold opacity-80">then {cue.selfie}</span>
        </p>
        {live && (
          <div className="relative aspect-[3/4] overflow-hidden rounded-2xl bg-black">
            {phase === "front" && back && <img src={back} alt="Your photo" className="absolute inset-0 size-full object-cover" />}
            <video ref={videoRef} playsInline muted autoPlay data-testid="camera-preview"
              className={phase === "back"
                ? "absolute inset-0 size-full object-cover"
                : "absolute left-3 top-3 aspect-[3/4] w-[32%] -scale-x-100 rounded-xl border-2 border-black object-cover"} />
            {!ready && <p className="absolute inset-x-0 bottom-4 text-center text-sm text-white/80">Opening the camera…</p>}
            {phase === "front" && ready && (
              <p className="absolute inset-x-0 bottom-6 text-center text-2xl font-semibold text-white drop-shadow" aria-live="polite">
                Now: {cue.selfie}! {countdown > 0 ? countdown : ""}
              </p>
            )}
          </div>
        )}
        {phase === "back" && (
          <button type="button" onClick={shoot} disabled={!ready} aria-label="Take the photo"
            className="mx-auto grid size-18 place-items-center rounded-full border-4 border-primary bg-card disabled:opacity-40">
            <Camera className="size-7 text-primary" aria-hidden />
          </button>
        )}

        {phase === "fallback" && (
          <div className="flex flex-col gap-3">
            {notice && <p className="rounded-2xl bg-muted p-3 text-sm text-muted-foreground">{notice}</p>}
            {back ? (
              <BeRealPhoto back={back} front={front} alt="Your photo" size="large" />
            ) : (
              <p className="rounded-2xl border border-dashed border-border p-6 text-center text-sm text-muted-foreground">
                A photo of this step is needed to tick it.
              </p>
            )}
            <label className="flex h-12 cursor-pointer items-center justify-center gap-2 rounded-2xl border border-primary/25 text-sm font-medium text-primary">
              <Camera className="size-4" aria-hidden /> {back ? "Change the photo" : "Take the photo"}
              <input type="file" accept="image/*" capture="environment" className="sr-only" aria-label="Photo of the step"
                onChange={(e) => pick(e.target.files?.[0], "back")} />
            </label>
            <label className="flex h-12 cursor-pointer items-center justify-center gap-2 rounded-2xl border border-border text-sm font-medium text-muted-foreground">
              <ImagePlus className="size-4" aria-hidden /> {front ? "Change the selfie" : "Add a selfie (optional)"}
              <input type="file" accept="image/*" capture="user" className="sr-only" aria-label="Selfie"
                onChange={(e) => pick(e.target.files?.[0], "front")} />
            </label>
          </div>
        )}

        {phase === "review" && back && <BeRealPhoto back={back} front={front} alt="Your photo" size="large" />}

        {(phase === "review" || phase === "fallback") && (
          <div className="flex gap-2">
            {phase === "review" && (
              <Button variant="outline" className="h-12 flex-1 rounded-2xl" onClick={retake} disabled={busy}>
                <RotateCcw aria-hidden /> Retake
              </Button>
            )}
            <Button className="h-12 flex-1 rounded-2xl" disabled={!back || busy} onClick={() => back && onSubmit(back, front)}>
              <Send aria-hidden /> {busy ? "Posting…" : "Post & tick"}
            </Button>
          </div>
        )}
      </div>
    </Sheet>
  );
}
