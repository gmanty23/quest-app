import { useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import type { TabId } from "@/components/layout/BottomNav";
import { PassportPage } from "@/pages/PassportPage";
import { QuestsPage } from "@/pages/QuestsPage";
import { TripDnaPage } from "@/pages/TripDnaPage";

export default function App() {
  const [tab, setTab] = useState<TabId>("quests");
  return (
    <AppShell tab={tab} onTab={setTab}>
      {tab === "quests" && <QuestsPage />}
      {tab === "passport" && <PassportPage />}
      {tab === "dna" && <TripDnaPage />}
    </AppShell>
  );
}
