import {
  Background,
  Controls,
  MiniMap,
  Panel,
  ReactFlow,
  useReactFlow,
  type Connection,
  type OnEdgesChange,
  type OnNodesChange,
} from "@xyflow/react";
import { useEffect } from "react";
import { usePrefs } from "../prefs";
import type { ArchEdge, ArchNode, Fix } from "../types";
import { ArchEdgeView } from "./ArchEdge";
import { ArchNodeView } from "./ArchNode";

const nodeTypes = { arch: ArchNodeView };
const edgeTypes = { arch: ArchEdgeView };

type Props = {
  nodes: ArchNode[];
  edges: ArchEdge[];
  onNodesChange: OnNodesChange<ArchNode>;
  onEdgesChange: OnEdgesChange<ArchEdge>;
  onConnect: (connection: Connection) => void;
  viewToken: number;
  story: string;
  notice: string;
  fix: Fix | null;
  onFix: () => void;
  onSelect: (selection: { nodeId: string | null; edgeId: string | null; nodeIds: string[] }) => void;
};

export function FlowCanvas(props: Props) {
  const { theme, t } = usePrefs();
  const light = theme === "light";
  return (
    <div className="canvas">
      <ReactFlow
        nodes={props.nodes}
        edges={props.edges}
        onNodesChange={props.onNodesChange}
        onEdgesChange={props.onEdgesChange}
        onConnect={props.onConnect}
        onSelectionChange={({ nodes: selectedNodes, edges: selectedEdges }) =>
          props.onSelect({
            nodeId: selectedNodes[0]?.id ?? null,
            edgeId: selectedNodes.length ? null : (selectedEdges[0]?.id ?? null),
            nodeIds: selectedNodes.map((node) => node.id),
          })
        }
        nodeTypes={nodeTypes}
        edgeTypes={edgeTypes}
        fitView
        multiSelectionKeyCode="Shift"
        selectionKeyCode="Shift"
        selectionOnDrag={false}
        deleteKeyCode={["Backspace", "Delete"]}
        proOptions={{ hideAttribution: false }}
        isValidConnection={(connection) =>
          Boolean(
            connection.source &&
              connection.target &&
              connection.source !== connection.target &&
              !props.edges.some((edge) => edge.source === connection.source && edge.target === connection.target),
          )
        }
        colorMode={theme}
        connectionLineStyle={{ stroke: light ? "#c56a22" : "#c4844a", strokeWidth: 1.6 }}
      >
        <Background gap={22} size={1.15} color={light ? "rgba(140, 90, 40, 0.28)" : "rgba(224, 138, 60, 0.28)"} />
        <Controls showInteractive={false} />
        <MiniMap
          pannable
          zoomable
          maskColor={light ? "rgba(246, 240, 228, 0.72)" : "rgba(18, 17, 14, 0.72)"}
          nodeColor={() => (light ? "#c4a27a" : "#6a533c")}
        />
        <FitView token={props.viewToken} />
        {(props.story || props.notice) && (
          <Panel position="top-left">
            <div className="story">
              {props.story && <p>{props.story}</p>}
              {props.notice && <p className="resolved-note">{props.notice}</p>}
              {props.fix && (
                <button type="button" className="primary" onClick={props.onFix}>
                  {t.applyFix}
                </button>
              )}
              {props.fix && <small>{props.fix.summary}</small>}
            </div>
          </Panel>
        )}
        {props.nodes.length === 0 && (
          <Panel position="top-center">
            <p className="empty-hint">{t.emptyCanvas}</p>
          </Panel>
        )}
      </ReactFlow>
    </div>
  );
}

function FitView({ token }: { token: number }) {
  const flow = useReactFlow();
  useEffect(() => {
    const frame = requestAnimationFrame(() => flow.fitView({ padding: 0.2, duration: 220 }));
    const later = window.setTimeout(() => flow.fitView({ padding: 0.2, duration: 280 }), 280);
    return () => {
      cancelAnimationFrame(frame);
      window.clearTimeout(later);
    };
  }, [token, flow]);
  return null;
}
