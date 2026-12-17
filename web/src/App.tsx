import { addEdge, ReactFlowProvider, useEdgesState, useNodesState, type Connection } from "@xyflow/react";
import { useEffect, useRef, useState } from "react";
import {
  createDesign,
  getCatalog,
  getDesign,
  getHome,
  getIncidents,
  getTemplates,
  putRun,
  remember,
  removeDesign,
  resolveStudy,
  updateDesign,
} from "./api";
import { FlowCanvas } from "./components/FlowCanvas";
import { Home } from "./components/Home";
import { Inspector } from "./components/Inspector";
import { Sidebar } from "./components/Sidebar";
import { TopBar } from "./components/TopBar";
import { applyLocalFix, breakDesign, edgeDefaults, fromDesign, makeNode, toDesign } from "./design";
import { caseTitle } from "./format";
import { LiveContext } from "./live";
import type { ArchEdge, ArchNode, DesignPayload, Fix, HomePayload, KindInfo, Origin, Schedule, Workload } from "./types";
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
  const [home, setHome] = useState<HomePayload | null>(null);
  const [place, setPlace] = useState<"home" | "bench">("home");
  const [origin, setOrigin] = useState<Origin>({ kind: "draft", ref: null });
  const [nodes, setNodes, onNodesChange] = useNodesState<ArchNode>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<ArchEdge>([]);
  const [name, setName] = useState("Proyecto");
  const [workload, setWorkload] = useState<Workload>({ rps: 220, read_ratio: 0.9 });
  const [story, setStory] = useState("");
  const [notice, setNotice] = useState("");
  const [fix, setFix] = useState<Fix | null>(null);
  const [schedules, setSchedules] = useState<Schedule[]>([]);
  const [savedId, setSavedId] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  const [bootError, setBootError] = useState<string | null>(null);
  const [homeError, setHomeError] = useState<string | null>(null);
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
  payloadRef.current = toDesign(name, nodes, edges, workload, story, fix, schedules);
  const sim = useSim(() => payloadRef.current, t.simFail);
  const openRef = useRef<(design: DesignPayload, asSaved: boolean, next: Origin) => void>(() => {});
  const playTimer = useRef(0);
  const placeRef = useRef(place);
  placeRef.current = place;
  const originRef = useRef(origin);
  originRef.current = origin;
  const loaded = useRef<Origin>({ kind: "draft", ref: null });
  const recoverAfter = useRef<number | null>(null);
  const busy = useRef(false);
  const snapRef = useRef(sim.snap);
  snapRef.current = sim.snap;

  openRef.current = (design, asSaved, next) => {
    window.clearTimeout(playTimer.current);
    const graph = fromDesign(design);
    setNodes(graph.nodes);
    setEdges(graph.edges);
    setName(design.name);
    setWorkload(design.workload);
    setStory(design.story || "");
    setNotice("");
    setFix(design.fix ?? null);
    setSchedules(design.schedules ?? []);
    setOrigin(next);
    originRef.current = next;
    loaded.current = next;
    setSavedId(asSaved ? design.id ?? null : null);
    setSelection({ nodeId: null, edgeId: null });
    setViewToken((value) => value + 1);
    recoverAfter.current = null;
    sim.setPlaying(false);
    sim.reset();
    if (design.fix && !asSaved && placeRef.current === "bench") {
      playTimer.current = window.setTimeout(() => sim.setPlaying(true), 80);
    }
  };

  useEffect(() => {
    let cancel = false;
    void (async () => {
      try {
        const [nextCatalog, nextTemplates, nextIncidents, nextHome] = await Promise.all([
          getCatalog(),
          getTemplates(),
          getIncidents(),
          getHome(),
        ]);
        if (cancel) return;
        setCatalog(nextCatalog);
        setTemplates(nextTemplates);
        setIncidents(nextIncidents);
        setHome(nextHome);
        const current = loaded.current;
        if (current.kind === "study") {
          const match = nextIncidents.find((item) => item.slug === current.ref);
          if (match) openRef.current(match, false, current);
        } else if (current.kind === "base") {
          const match = nextTemplates.find((item) => item.slug === current.ref);
          if (match) openRef.current(match, false, current);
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
      if (placeRef.current !== "bench") return;
      const tag = (event.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (event.code !== "Space") return;
      event.preventDefault();
      sim.setPlaying((value) => !value);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [sim.setPlaying]);

  useEffect(() => {
    const slug = origin.kind === "study" ? origin.ref : null;
    if (!slug || recoverAfter.current === null || !sim.snap) return;
    if (sim.time <= recoverAfter.current) return;
    if (sim.snap.global.error_rate > 0.05) return;
    recoverAfter.current = null;
    void resolveStudy(slug)
      .then((next) => {
        setHome(next);
        setNotice(t.caseResolved);
      })
      .catch((err) => {
        sim.setError(err instanceof Error ? err.message : t.homeFail);
      });
  }, [origin, sim.snap, sim.time, sim.setError, t.caseResolved, t.homeFail]);

  useEffect(() => {
    if (place !== "bench" || origin.kind !== "project" || !origin.ref || !sim.snap) return;
    const id = origin.ref;
    const global = sim.snap.global;
    const timer = window.setTimeout(() => {
      void putRun(id, {
        bottleneck: global.bottleneck,
        error_rate: global.error_rate,
        p95_ms: global.p95_ms,
      }).catch((err) => {
        sim.setError(err instanceof Error ? err.message : t.saveFail);
      });
    }, 700);
    return () => window.clearTimeout(timer);
  }, [place, origin.kind, origin.ref, sim.snap, sim.setError, t.saveFail]);

  if (!ready || !home) {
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
    const id = `e-${Math.random().toString(36).slice(2, 10)}`;
    const data = edgeDefaults(source?.data.kind, target?.data.kind);
    setEdges((current) => addEdge({ ...connection, id, type: "arch", data }, current));
  };

  const group = origin.kind === "study" ? t.study : origin.kind === "base" ? t.baseWord : t.project;
  const backName = origin.kind === "study" ? caseTitle(name) : name;

  return (
    <LiveContext.Provider value={{ snap: sim.snap, playing: sim.playing }}>
      {place === "home" && (
        <Home
          home={home}
          templates={templates}
          error={homeError}
          onContinue={() => void guard(continueLast)}
          onOpenStudy={(slug) => void guard(() => openStudy(slug))}
          onOpenProject={(id) => void guard(() => openProject(id))}
          onOpenBase={(design) => void guard(() => openBase(design))}
          onCreate={() => blank(t.projectName)}
          onDelete={(id) => void guard(() => deleteProject(id))}
          onImport={(file) => void guard(() => importJson(file))}
        />
      )}
      <div className={place === "bench" ? "app" : "app is-hidden"} aria-hidden={place !== "bench"}>
        <TopBar
          group={group}
          backName={backName}
          onHome={() => void goHome()}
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
            recoverAfter.current = null;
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
            setNotice("");
            setFix(null);
            recoverAfter.current = null;
            sim.reset();
          }}
          schedules={schedules}
          onSave={() => void save()}
          onExport={exportJson}
          onImport={(file) => void guard(() => importJson(file))}
        />
        <Sidebar
          catalog={catalog}
          onAdd={(kind) => {
            setNodes((current) => [...current, makeNode(kind, current.length, current)]);
            setViewToken((value) => value + 1);
          }}
        />
        <FlowCanvas
          nodes={nodes}
          edges={edges}
          onNodesChange={onNodesChange}
          onEdgesChange={onEdgesChange}
          onConnect={onConnect}
          viewToken={viewToken}
          story={story}
          notice={notice}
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
          schedules={schedules}
          onSchedules={setSchedules}
          onDeleteNode={removeNode}
          onDeleteEdge={(id) => {
            setEdges((current) => current.filter((edge) => edge.id !== id));
            setSelection({ nodeId: null, edgeId: null });
          }}
        />
      </div>
    </LiveContext.Provider>
  );

  function canvasMatches(next: Origin) {
    return loaded.current.kind === next.kind && loaded.current.ref === next.ref && next.ref !== null;
  }

  function enter(next: Origin, design: DesignPayload, asSaved: boolean) {
    if (canvasMatches(next)) {
      placeRef.current = "bench";
      setPlace("bench");
      setViewToken((value) => value + 1);
      return;
    }
    placeRef.current = "bench";
    setPlace("bench");
    openRef.current(design, asSaved, next);
  }

  async function guard(task: () => Promise<void> | void) {
    if (busy.current) return;
    busy.current = true;
    try {
      await task();
    } finally {
      busy.current = false;
    }
  }

  async function openStudy(slug: string) {
    const design = incidents.find((item) => item.slug === slug);
    if (!design) return;
    try {
      setHome(await remember("study", slug));
      enter({ kind: "study", ref: slug }, design, false);
      setHomeError(null);
    } catch (err) {
      setHomeError(err instanceof Error ? err.message : t.homeFail);
    }
  }

  async function openProject(id: string) {
    try {
      const next = { kind: "project" as const, ref: id };
      if (canvasMatches(next)) {
        setHome(await remember("project", id));
        placeRef.current = "bench";
        setPlace("bench");
        setViewToken((value) => value + 1);
        setHomeError(null);
        return;
      }
      const [design, nextHome] = await Promise.all([getDesign(id), remember("project", id)]);
      setHome(nextHome);
      enter(next, design, true);
      setHomeError(null);
    } catch (err) {
      setHomeError(err instanceof Error ? err.message : t.homeFail);
    }
  }

  async function openBase(design: DesignPayload) {
    if (!design.slug) return;
    try {
      setHome(await remember("base", design.slug));
      enter({ kind: "base", ref: design.slug }, design, false);
      setHomeError(null);
    } catch (err) {
      setHomeError(err instanceof Error ? err.message : t.homeFail);
    }
  }

  async function continueLast() {
    const resume = home?.resume;
    if (!resume) return;
    if (resume.kind === "study") await openStudy(resume.ref);
    else if (resume.kind === "project") await openProject(resume.ref);
    else {
      const design = templates.find((item) => item.slug === resume.ref);
      if (design) await openBase(design);
    }
  }

  function applyFix() {
    if (!fix) return;
    const next = applyLocalFix(nodes, edges, workload, fix);
    setNodes(next.nodes);
    setEdges(next.edges);
    setWorkload(next.workload);
    setStory("");
    setNotice("");
    setFix(null);
    if (origin.kind === "study" && origin.ref) {
      recoverAfter.current = sim.time;
      sim.setPlaying(true);
    }
  }

  function removeNode(id: string) {
    setNodes((current) => current.filter((node) => node.id !== id));
    setEdges((current) => current.filter((edge) => edge.source !== id && edge.target !== id));
    setSelection({ nodeId: null, edgeId: null });
  }

  function blank(label: string) {
    const users = catalog.find((kind) => kind.type === "traffic");
    placeRef.current = "bench";
    setPlace("bench");
    setNodes(users ? [makeNode(users, 0, [])] : []);
    setEdges([]);
    const next: Origin = { kind: "draft", ref: null };
    setOrigin(next);
    originRef.current = next;
    loaded.current = next;
    setName(label);
    setWorkload({ rps: 80, read_ratio: 0.9 });
    setStory(t.blankStory);
    setNotice("");
    setFix(null);
    setSchedules([]);
    setSavedId(null);
    setViewToken((value) => value + 1);
    recoverAfter.current = null;
    sim.setPlaying(false);
    sim.reset();
  }

  async function flushRun(id: string) {
    const snap = snapRef.current;
    if (!snap) return;
    await putRun(id, {
      bottleneck: snap.global.bottleneck,
      error_rate: snap.global.error_rate,
      p95_ms: snap.global.p95_ms,
    });
  }

  async function goHome() {
    sim.setPlaying(false);
    try {
      const current = originRef.current;
      if (current.kind === "project" && current.ref) await flushRun(current.ref);
      setHome(await getHome());
      setHomeError(null);
      placeRef.current = "home";
      setPlace("home");
    } catch (err) {
      sim.setError(err instanceof Error ? err.message : t.homeFail);
    }
  }

  async function save() {
    const payload = toDesign(name, nodes, edges, workload, story, fix, schedules);
    try {
      const stored = savedId ? await updateDesign(savedId, payload) : await createDesign(payload);
      const id = stored.id ?? null;
      setSavedId(id);
      if (id && snapRef.current) await flushRun(id);
      if (id && originRef.current.kind !== "study") {
        const next: Origin = { kind: "project", ref: id };
        setOrigin(next);
        originRef.current = next;
        loaded.current = next;
        setHome(await remember("project", id));
      } else {
        setHome(await getHome());
      }
      sim.setError(null);
    } catch (err) {
      sim.setError(err instanceof Error ? err.message : t.saveFail);
    }
  }

  function exportJson() {
    const payload = toDesign(name, nodes, edges, workload, story, fix, schedules);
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
      const stored = await createDesign({
        name: raw.name || t.imported,
        nodes: raw.nodes,
        edges: raw.edges,
        workload: raw.workload ?? { rps: 100, read_ratio: 0.9 },
        story: raw.story || "",
        fix: raw.fix ?? null,
        schedules: raw.schedules ?? [],
      });
      if (!stored.id) throw new Error(t.saveFail);
      setHome(await remember("project", stored.id));
      enter({ kind: "project", ref: stored.id }, stored, true);
      sim.setError(null);
      setHomeError(null);
    } catch (err) {
      const message = err instanceof Error ? err.message : t.importFail;
      sim.setError(message);
      setHomeError(message);
    }
  }

  async function deleteProject(id: string) {
    await removeDesign(id);
    if (loaded.current.kind === "project" && loaded.current.ref === id) {
      const next: Origin = { kind: "draft", ref: null };
      loaded.current = next;
      originRef.current = next;
      setOrigin(next);
      setSavedId(null);
    }
    setHome(await getHome());
  }
}

function bootMessage(error: string, fallback: string) {
  if (/fetch|network|failed/i.test(error)) return fallback;
  return error;
}
