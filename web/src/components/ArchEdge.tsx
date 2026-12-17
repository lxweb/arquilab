import { BaseEdge, getSmoothStepPath, type EdgeProps } from "@xyflow/react";
import { useLive } from "../live";
import type { ArchEdge } from "../types";

export function ArchEdgeView(props: EdgeProps<ArchEdge>) {
  const { snap, playing } = useLive();
  const [path] = getSmoothStepPath(props);
  const flow = snap?.edges[props.id]?.rps ?? 0;
  const target = snap?.nodes[props.target];
  const hot = Boolean(flow > 0 && target && (target.status === "hot" || target.status === "down"));
  return (
    <BaseEdge
      id={props.id}
      path={path}
      className={playing && flow > 0.5 ? "flowing" : undefined}
      style={{
        stroke: hot ? "#e15d45" : "#c4844a",
        strokeWidth: 1.45 + Math.min(3.2, Math.log10(1 + flow)),
      }}
    />
  );
}
