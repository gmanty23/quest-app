import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import type { TabId } from "@/components/layout/BottomNav";
import { useAppState } from "@/lib/queries";
import { DestinationPage } from "@/pages/DestinationPage";
import { InterestsStep } from "@/pages/InterestsStep";
import { PassportPage } from "@/pages/PassportPage";
import { QuestsPage } from "@/pages/QuestsPage";
import { TripDnaPage } from "@/pages/TripDnaPage";

export function makeQueryClient() {
  return new QueryClient({ defaultOptions: { queries: { retry: 1, staleTime: 5_000 } } });
}

export default function App({ client }: { client?: QueryClient }) {
  const [qc] = useState(() => client ?? makeQueryClient());
  return (
    <QueryClientProvider client={qc}>
      <Root />
    </QueryClientProvider>
  );
}

/** First run (decision #97): destination -> interests (asked once) -> the tabs, starting on Quests (first board). */
function Root() {
  const { data } = useAppState();
  const [tab, setTab] = useState<TabId>("quests");
  const [changingCity, setChangingCity] = useState(false);
  if (data && (data.needs_destination || changingCity)) {
    return <DestinationPage state={data} onChosen={() => { setChangingCity(false); setTab("quests"); }} />;
  }
  if (data?.needs_interests) return <InterestsStep state={data} onChangeCity={() => setChangingCity(true)} />;
  return (
    <AppShell tab={tab} onTab={setTab}>
      {tab === "quests" && <QuestsPage />}
      {tab === "passport" && <PassportPage />}
      {tab === "dna" && <TripDnaPage onTripCreated={() => setTab("quests")} />}
    </AppShell>
  );
}
