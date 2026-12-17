import { useEffect, useRef, useState } from "react";
import { simulateStep } from "./api";
import type { DesignPayload, SimState, Snapshot } from "./types";

export function useSim(getPayload: () => DesignPayload, failLabel = "No pude simular") {
  const getRef = useRef(getPayload);
  getRef.current = getPayload;
  const stateRef = useRef<SimState>({});
  const epoch = useRef(0);
  const speedRef = useRef(1);
  const failRef = useRef(failLabel);
  failRef.current = failLabel;
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [time, setTime] = useState(0);
  const [error, setError] = useState<string | null>(null);
  speedRef.current = speed;

  useEffect(() => {
    if (!playing) return;
    let stop = false;
    let timer = 0;
    const run = async () => {
      const ticket = epoch.current;
      const dt = 0.2 * speedRef.current;
      try {
        const next = await simulateStep(getRef.current(), stateRef.current, dt);
        if (stop) return;
        if (ticket !== epoch.current) {
          timer = window.setTimeout(run, 40);
          return;
        }
        stateRef.current = next.state;
        setSnap(next);
        setTime((value) => value + dt);
        setError(null);
      } catch (err) {
        if (stop) return;
        setError(err instanceof Error ? err.message : failRef.current);
        setPlaying(false);
        return;
      }
      timer = window.setTimeout(run, 200);
    };
    void run();
    return () => {
      stop = true;
      window.clearTimeout(timer);
    };
  }, [playing]);

  const reset = () => {
    epoch.current += 1;
    stateRef.current = {};
    setSnap(null);
    setTime(0);
  };

  return { playing, setPlaying, speed, setSpeed, snap, time, reset, error, setError };
}
