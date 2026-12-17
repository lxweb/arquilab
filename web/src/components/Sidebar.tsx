import { usePrefs } from "../prefs";
import type { DesignPayload, KindInfo } from "../types";

type Props = {
  catalog: KindInfo[];
  templates: DesignPayload[];
  incidents: DesignPayload[];
  saved: DesignPayload[];
  onAdd: (kind: KindInfo) => void;
  onOpen: (design: DesignPayload, saved: boolean) => void;
  onDelete: (id: string) => void;
  onBlank: () => void;
};

export function Sidebar(props: Props) {
  const { t } = usePrefs();
  return (
    <aside className="side">
      <section>
        <p className="kicker">{t.parts}</p>
        <div className="palette">
          {props.catalog.map((kind) => (
            <button key={kind.type} type="button" className="piece" onClick={() => props.onAdd(kind)} title={kind.blurb}>
              <strong>{kind.label}</strong>
              <span>{kind.blurb}</span>
            </button>
          ))}
        </div>
      </section>
      <section>
        <p className="kicker">{t.templates}</p>
        <div className="list">
          {props.templates.map((design) => (
            <button key={design.slug} type="button" onClick={() => props.onOpen(design, false)}>
              {design.name}
            </button>
          ))}
        </div>
      </section>
      <section>
        <p className="kicker">{t.incidents}</p>
        <div className="list">
          {props.incidents.map((design) => (
            <button key={design.slug} type="button" className="incident" onClick={() => props.onOpen(design, false)}>
              {design.name.replace(/^(Incidente|Incident):\s*/, "")}
            </button>
          ))}
        </div>
      </section>
      <section className="saved">
        <p className="kicker">{t.onThisMachine}</p>
        {props.saved.length === 0 && <p className="quiet">{t.nothingSaved}</p>}
        <div className="list">
          {props.saved.map((design) => (
            <div key={design.id} className="saved-row">
              <button type="button" onClick={() => props.onOpen(design, true)}>
                {design.name}
              </button>
              {design.id && (
                <button type="button" className="icon" onClick={() => props.onDelete(design.id!)} aria-label={t.deleteNamed(design.name)}>
                  ×
                </button>
              )}
            </div>
          ))}
        </div>
        <button type="button" className="ghost" onClick={props.onBlank}>
          {t.blank}
        </button>
      </section>
    </aside>
  );
}
