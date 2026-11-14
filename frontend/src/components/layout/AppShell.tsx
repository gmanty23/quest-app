import type { ReactNode } from "react";
import { ToastProvider } from "@/components/Toast";
import { BottomNav, type TabId } from "./BottomNav";

export function AppShell({ tab, onTab, children }: { tab: TabId; onTab: (t: TabId) => void; children: ReactNode }) {
  return (
    <div className="mx-auto flex h-dvh max-w-md flex-col bg-background">
      <div className="relative flex-1 overflow-hidden">
        <ToastProvider>
          <main key={tab} className="scrollbar-hide h-full overflow-y-auto pb-28">
            {children}
          </main>
          <BottomNav tab={tab} onChange={onTab} />
        </ToastProvider>
      </div>
    </div>
  );
}
