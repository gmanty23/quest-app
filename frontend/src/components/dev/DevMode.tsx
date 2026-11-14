import { createContext, useContext, useMemo, useState, type ReactNode } from "react";

interface DevModeApi {
  open: boolean;
  setOpen: (o: boolean) => void;
}
const Ctx = createContext<DevModeApi>({ open: false, setOpen: () => {} });
export const useDevMode = () => useContext(Ctx);

export function DevModeProvider({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const value = useMemo(() => ({ open, setOpen }), [open]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
