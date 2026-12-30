import { createContext, useContext } from "react";

import type { Vehicle } from "../api";

export interface VehicleContextValue {
  vehicles: Vehicle[];
  activeVehicle: Vehicle | null;
  activeVehicleId: number | null;
  setActiveVehicleId: (id: number) => void;
  reloadVehicles: () => Promise<void>;
  loadingVehicles: boolean;
}

export const VehicleContext = createContext<VehicleContextValue | null>(null);

export function useVehicle(): VehicleContextValue {
  const context = useContext(VehicleContext);
  if (!context) throw new Error("useVehicle must be used inside AppShell");
  return context;
}
