import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import type { TabId } from "@/components/layout/BottomNav";
import { PassportPage } from "@/pages/PassportPage";
import { QuestsPage } from "@/pages/QuestsPage";
import { TripDnaPage } from "@/pages/TripDnaPage";

export function makeQueryClient() {
  return new QueryClient({ defaultOptions: { queries: { retry: 1, staleTime: 5_000 } } });
}

export default function App({ client }: { client?: QueryClient }) {
  const [qc] = useState(() => client ?? makeQueryClient());
  const [tab, setTab] = useState<TabId>("quests");
  return (
    <QueryClientProvider client={qc}>
      <AppShell tab={tab} onTab={setTab}>
        {tab === "quests" && <QuestsPage />}
        {tab === "passport" && <PassportPage />}
        {tab === "dna" && <TripDnaPage />}
      </AppShell>
    </QueryClientProvider>
  );
}
