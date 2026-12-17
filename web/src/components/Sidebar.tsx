import type { AwsPiece } from "../aws";
import { usePrefs } from "../prefs";
import type { KindInfo } from "../types";

type Props = {
  catalog: KindInfo[];
  services?: AwsPiece[];
  onAdd: (kind: KindInfo) => void;
  onAddService?: (piece: AwsPiece) => void;
};

export function Sidebar(props: Props) {
  const { t } = usePrefs();
  const services = props.services ?? [];
  return (
    <aside className="side">
      <section>
        <p className="kicker">{services.length ? t.awsParts : t.parts}</p>
        <div className="palette">
          {services.length
            ? services.map((piece) => {
                const label = piece.id ? t.awsServices[piece.id] : t.kinds[piece.kind];
                const blurb = piece.id ? t.awsBlurbs[piece.id] : t.about[piece.kind];
                return (
                  <button key={`${piece.kind}-${piece.id}`} type="button" className="piece" onClick={() => props.onAddService?.(piece)} title={blurb}>
                    <strong>{label}</strong>
                    <span>{blurb}</span>
                  </button>
                );
              })
            : props.catalog.map((kind) => (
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
