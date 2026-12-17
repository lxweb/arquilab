import { usePrefs } from "../prefs";
import type { KindInfo } from "../types";

type Props = {
  catalog: KindInfo[];
  onAdd: (kind: KindInfo) => void;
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
    </aside>
  );
}
