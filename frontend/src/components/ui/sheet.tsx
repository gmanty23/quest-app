import * as Dialog from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: string;
  children: ReactNode;
  /** "bottom" = sheet that slides up (default); "center" = modal card. */
  variant?: "bottom" | "center";
  className?: string;
}

/** Bottom sheet / centered modal on top of Radix Dialog (focus trap, Escape, aria). */
export function Sheet({ open, onOpenChange, title, description, children, variant = "bottom", className }: Props) {
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-foreground/30 backdrop-blur-[2px] data-[state=open]:animate-in data-[state=open]:fade-in-0" />
        <Dialog.Content
          aria-describedby={undefined}
          className={cn(
            "fixed z-50 mx-auto border-2 border-foreground bg-card shadow-sticker outline-none max-w-md",
            variant === "bottom"
              ? "inset-x-0 bottom-0 max-h-[85dvh] overflow-y-auto rounded-t-3xl border-b-0 p-6 pt-3 data-[state=open]:animate-in data-[state=open]:slide-in-from-bottom"
              : "inset-x-4 top-1/2 max-h-[90dvh] -translate-y-1/2 overflow-y-auto rounded-3xl p-6 data-[state=open]:animate-in data-[state=open]:fade-in-0",
            className,
          )}
        >
          {variant === "bottom" && <div className="mx-auto mb-3 h-1.5 w-12 rounded-full bg-foreground/25" aria-hidden />}
          <div className="mb-4 flex items-start justify-between gap-3">
            <div>
              <Dialog.Title className="font-display text-2xl font-extrabold leading-tight tracking-tight">{title}</Dialog.Title>
              {description ? <Dialog.Description className="mt-1 text-sm text-muted-foreground">{description}</Dialog.Description> : null}
            </div>
            <Dialog.Close className="rounded-full border-2 border-foreground p-1.5 text-foreground hover:bg-accent" aria-label="Close">
              <X className="size-4" />
            </Dialog.Close>
          </div>
          {children}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

export function Chip({
  children, onClick, active, dashed, className, disabled, ...rest
}: {
  children: ReactNode; onClick?: () => void; active?: boolean; dashed?: boolean; className?: string; disabled?: boolean;
} & Omit<React.ButtonHTMLAttributes<HTMLButtonElement>, "onClick" | "className" | "children" | "disabled">) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-pressed={active}
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border-2 px-3.5 py-2 text-sm font-semibold transition-colors disabled:opacity-50",
        dashed ? "border-dashed border-primary/40 text-primary hover:bg-primary/5" : "border-primary/25 bg-primary/10 text-primary hover:bg-primary/15",
        active && "border-foreground bg-primary text-primary-foreground shadow-sticker-sm hover:bg-primary/90",
        className,
      )}
      {...rest}
    >
      {children}
    </button>
  );
}
