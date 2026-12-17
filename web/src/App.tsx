import { addEdge, ReactFlowProvider, useEdgesState, useNodesState, type Connection } from "@xyflow/react";
import { useEffect, useRef, useState } from "react";
import { createDesign, getCatalog, getDesigns, getIncidents, getTemplates, removeDesign, updateDesign } from "./api";
import { FlowCanvas } from "./components/FlowCanvas";
import { Inspector } from "./components/Inspector";
import { Sidebar } from "./components/Sidebar";
import { TopBar } from "./components/TopBar";
import { applyLocalFix, breakDesign, edgeDefaults, fromDesign, makeNode, toDesign } from "./design";
import { LiveContext } from "./live";
import type { ArchEdge, ArchNode, DesignPayload, Fix, KindInfo, Workload } from "./types";
import { usePrefs } from "./prefs";
import { useSim } from "./useSim";

export function App() {
  return (
    <ReactFlowProvider>
      <Workbench />
    </ReactFlowProvider>
  );
}

function Workbench() {
  const { locale, t } = usePrefs();
  const [catalog, setCatalog] = useState<KindInfo[]>([]);
  const [templates, setTemplates] = useState<DesignPayload[]>([]);
  const [incidents, setIncidents] = useState<DesignPayload[]>([]);
  const [saved, setSaved] = useState<DesignPayload[]>([]);
  const [nodes, setNodes, onNodesChange] = useNodesState<ArchNode>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<ArchEdge>([]);
  const [name, setName] = useState("Web con caché");
  const [workload, setWorkload] = useState<Workload>({ rps: 220, read_ratio: 0.9 });
  const [story, setStory] = useState("");
  const [fix, setFix] = useState<Fix | null>(null);
  const [savedId, setSavedId] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  const [bootError, setBootError] = useState<string | null>(null);
  const [viewToken, setViewToken] = useState(0);
  const [selection, setSelection] = useState<{ nodeId: string | null; edgeId: string | null }>({
    nodeId: null,
    edgeId: null,
  });

  const payloadRef = useRef<DesignPayload>({
    name,
    nodes: [],
    edges: [],
    workload,
    story,
    fix,
  });
  payloadRef.current = toDesign(name, nodes, edges, workload, story, fix);
  const sim = useSim(() => payloadRef.current, t.simFail);
  const openRef = useRef<(design: DesignPayload, asSaved: boolean) => void>(() => {});
  const playTimer = useRef(0);
  const sourceRef = useRef<{ slug: string | null; saved: boolean }>({ slug: "web-cache", saved: false });

  openRef.current = (design, asSaved) => {
    window.clearTimeout(playTimer.current);
    const graph = fromDesign(design);
    setNodes(graph.nodes);
    setEdges(graph.edges);
    setName(design.name);
    setWorkload(design.workload);
    setStory(design.story || "");
    setFix(design.fix ?? null);
    sourceRef.current = { slug: asSaved ? null : design.slug ?? null, saved: asSaved };
    setSavedId(asSaved ? design.id ?? null : null);
    setSelection({ nodeId: null, edgeId: null });
    setViewToken((value) => value + 1);
    sim.setPlaying(false);
    sim.reset();
    if (design.fix && !asSaved) {
      playTimer.current = window.setTimeout(() => sim.setPlaying(true), 80);
    }
  };

  useEffect(() => {
    let cancel = false;
    void (async () => {
      try {
        const [nextCatalog, nextTemplates, nextIncidents, nextSaved] = await Promise.all([
          getCatalog(),
          getTemplates(),
          getIncidents(),
          getDesigns(),
        ]);
        if (cancel) return;
        setCatalog(nextCatalog);
        setTemplates(nextTemplates);
        setIncidents(nextIncidents);
        setSaved(nextSaved);
        const source = sourceRef.current;
        const match =
          !source.saved && source.slug
            ? [...nextTemplates, ...nextIncidents].find((item) => item.slug === source.slug)
            : undefined;
        if (match) openRef.current(match, false);
        else if (!ready) {
          const first = nextTemplates.find((item) => item.slug === "web-cache") ?? nextTemplates[0];
          if (first) openRef.current(first, false);
        }
        setReady(true);
        setBootError(null);
      } catch (err) {
        if (!cancel) setBootError(err instanceof Error ? err.message : "Sin API");
      }
    })();
    return () => {
      cancel = true;
    };
  }, [locale]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const tag = (event.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (event.code !== "Space") return;
      event.preventDefault();
      sim.setPlaying((value) => !value);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [sim.setPlaying]);

  if (!ready) {
    return (
      <main className="boot">
        <p className="kicker">Arquilab</p>
        <h1>{bootError ? t.bootFail : t.bootTitle}</h1>
        <p>{bootError ? bootMessage(bootError, t.bootNetwork) : t.bootLoading}</p>
      </main>
    );
  }

  const onConnect = (connection: Connection) => {
    if (!connection.source || !connection.target) return;
    const source = nodes.find((node) => node.id === connection.source);
    const target = nodes.find((node) => node.id === connection.target);
    setEdges((current) =>
      addEdge(
        {
          ...connection,
          id: `e-${crypto.randomUUID().slice(0, 8)}`,
          type: "arch",
          data: edgeDefaults(source?.data.kind, target?.data.kind),
        },
        current,
      ),
    );
  };

  const open = (design: DesignPayload, asSaved: boolean) => openRef.current(design, asSaved);

  return (
    <LiveContext.Provider value={{ snap: sim.snap, playing: sim.playing }}>
      <div className="app">
        <TopBar
          name={name}
          workload={workload}
          playing={sim.playing}
          speed={sim.speed}
          time={sim.time}
          snap={sim.snap}
          error={sim.error}
          onName={setName}
          onWorkload={setWorkload}
          onPlay={() => sim.setPlaying((value) => !value)}
          onReset={() => {
            sim.reset();
            sim.setPlaying(false);
          }}
          onSpeed={sim.setSpeed}
          onBreak={() => {
            const next = breakDesign(nodes, edges, workload, {
              cold: t.breakCold,
              external: t.breakExternal,
              replica: t.breakReplica,
              slow: t.breakSlow,
            });
            setNodes(next.nodes);
            setEdges(next.edges);
            setWorkload(next.workload);
            setStory(next.story);
            setFix(null);
            sim.reset();
          }}
          onSave={() => void save()}
          onExport={exportJson}
          onImport={(file) => void importJson(file)}
        />
        <Sidebar
          catalog={catalog}
          templates={templates}
          incidents={incidents}
          saved={saved}
          onAdd={(kind) => {
            setNodes((current) => [...current, makeNode(kind, current.length, current)]);
            setViewToken((value) => value + 1);
          }}
          onOpen={open}
          onDelete={(id) => void deleteSaved(id)}
          onBlank={blank}
        />
        <FlowCanvas
          nodes={nodes}
          edges={edges}
          onNodesChange={onNodesChange}
          onEdgesChange={onEdgesChange}
          onConnect={onConnect}
          viewToken={viewToken}
          story={story}
          fix={fix}
          onFix={applyFix}
          onSelect={(next) =>
            setSelection((current) =>
              current.nodeId === next.nodeId && current.edgeId === next.edgeId ? current : next,
            )
          }
        />
        <Inspector
          node={nodes.find((node) => node.id === selection.nodeId)}
          edge={edges.find((edge) => edge.id === selection.edgeId)}
          snap={sim.snap}
          onNode={(id, patch) => setNodes((current) => current.map((node) => (node.id === id ? patch(node) : node)))}
          onEdge={(id, patch) => setEdges((current) => current.map((edge) => (edge.id === id ? patch(edge) : edge)))}
          onDeleteNode={removeNode}
          onDeleteEdge={(id) => {
            setEdges((current) => current.filter((edge) => edge.id !== id));
            setSelection({ nodeId: null, edgeId: null });
          }}
        />
      </div>
    </LiveContext.Provider>
  );

  function applyFix() {
    if (!fix) return;
    const next = applyLocalFix(nodes, edges, workload, fix);
    setNodes(next.nodes);
    setEdges(next.edges);
    setWorkload(next.workload);
    setStory("");
    setFix(null);
  }

  function removeNode(id: string) {
    setNodes((current) => current.filter((node) => node.id !== id));
    setEdges((current) => current.filter((edge) => edge.source !== id && edge.target !== id));
    setSelection({ nodeId: null, edgeId: null });
  }

  function blank() {
    const users = catalog.find((kind) => kind.type === "traffic");
    setNodes(users ? [makeNode(users, 0, [])] : []);
    setEdges([]);
    sourceRef.current = { slug: null, saved: false };
    setName(t.blankName);
    setWorkload({ rps: 80, read_ratio: 0.9 });
    setStory(t.blankStory);
    setFix(null);
    setSavedId(null);
    setViewToken((value) => value + 1);
    sim.setPlaying(false);
    sim.reset();
  }

  async function save() {
    const payload = toDesign(name, nodes, edges, workload, story, fix);
    try {
      const stored = savedId ? await updateDesign(savedId, payload) : await createDesign(payload);
      setSavedId(stored.id ?? null);
      setSaved(await getDesigns());
      sim.setError(null);
    } catch (err) {
      sim.setError(err instanceof Error ? err.message : t.saveFail);
    }
  }

  function exportJson() {
    const payload = toDesign(name, nodes, edges, workload, story, fix);
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${payload.name}.arquilab.json`;
    link.click();
    URL.revokeObjectURL(url);
  }

  async function importJson(file: File) {
    try {
      const raw = JSON.parse(await file.text()) as DesignPayload;
      if (!Array.isArray(raw.nodes) || !Array.isArray(raw.edges)) throw new Error(t.importShape);
      sourceRef.current = { slug: null, saved: false };
      open({
        ...raw,
        name: raw.name || t.imported,
        workload: raw.workload ?? { rps: 100, read_ratio: 0.9 },
        story: raw.story || "",
        fix: raw.fix ?? null,
      }, false);
      sim.setError(null);
    } catch (err) {
      sim.setError(err instanceof Error ? err.message : t.importFail);
    }
  }

  async function deleteSaved(id: string) {
    await removeDesign(id);
    if (savedId === id) setSavedId(null);
    setSaved(await getDesigns());
  }
}

function bootMessage(error: string, fallback: string) {
  if (/fetch|network|failed/i.test(error)) return fallback;
  return error;
}
