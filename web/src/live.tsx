import { createContext, useContext } from "react";
import type { Snapshot } from "./types";

export type LiveValue = {
  snap: Snapshot | null;
  playing: boolean;
};

export const LiveContext = createContext<LiveValue>({ snap: null, playing: false });

export function useLive() {
  return useContext(LiveContext);
}
