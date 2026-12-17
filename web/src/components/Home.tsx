import { caseTitle, formatWhen } from "../format";
import { usePrefs } from "../prefs";
import type { DesignPayload, HomePayload, HomeProject } from "../types";

type Props = {
  home: HomePayload;
  templates: DesignPayload[];
  error: string | null;
  onContinue: () => void;
  onOpenStudy: (slug: string) => void;
  onOpenProject: (id: string) => void;
  onOpenBase: (design: DesignPayload) => void;
  onCreate: () => void;
  onDelete: (id: string) => void;
  onImport: (file: File) => void;
};

export function Home(props: Props) {
  const { locale, setLocale, theme, setTheme, t } = usePrefs();
  const next = props.home.study.find((step) => step.status !== "resolved");
  const resume = props.home.resume;
  return (
    <main className="home">
      <header className="home-head">
        <div>
          <p className="kicker">{t.kicker}</p>
          <h1>Arquilab</h1>
          <p className="lede">{t.homeLede}</p>
        </div>
        <div className="prefs" role="group" aria-label={t.language}>
          <button type="button" className={locale === "es" ? "on" : ""} onClick={() => setLocale("es")} aria-pressed={locale === "es"}>
            ES
          </button>
          <button type="button" className={locale === "en" ? "on" : ""} onClick={() => setLocale("en")} aria-pressed={locale === "en"}>
            EN
          </button>
          <button
            type="button"
            onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
            aria-pressed={theme === "light"}
            aria-label={theme === "dark" ? t.themeToLight : t.themeToDark}
          >
            {theme === "dark" ? t.themeToLight : t.themeToDark}
          </button>
        </div>
      </header>
      {resume && (
        <button type="button" className="continue" onClick={props.onContinue}>
          <span className="kicker">{t.continueLabel}</span>
          <strong>{resume.kind === "study" ? caseTitle(resume.name) : resume.name}</strong>
          <em>{resume.kind === "study" ? t.study : resume.kind === "base" ? t.baseWord : t.project}</em>
        </button>
      )}
      {props.error && <p className="hot home-error">{props.error}</p>}
      <div className="shelves">
        <section className="shelf" aria-labelledby="study-title">
          <p className="kicker">{t.study}</p>
          <h2 id="study-title">{t.studyTitle}</h2>
          <p className="quiet">{t.studyLead}</p>
          <p className="next-line">{next ? t.nextCase(caseTitle(next.name)) : t.studyDone}</p>
          <ol className="path">
            {props.home.study.map((step) => {
              const title = caseTitle(step.name);
              const status =
                step.status === "resolved" ? t.statusResolved : step.status === "started" ? t.statusStarted : t.statusNew;
              return (
                <li key={step.slug} className={step.slug === next?.slug ? "next" : step.status}>
                  <button type="button" onClick={() => props.onOpenStudy(step.slug)} aria-current={step.slug === next?.slug ? "step" : undefined}>
                    <span className="status">{status}</span>
                    <strong>{title}</strong>
                  </button>
                </li>
              );
            })}
          </ol>
        </section>
        <section className="shelf" aria-labelledby="projects-title">
          <p className="kicker">{t.projects}</p>
          <h2 id="projects-title">{t.projectsTitle}</h2>
          <p className="quiet">{t.projectsLead}</p>
          <div className="home-actions">
            <button type="button" className="primary" onClick={props.onCreate}>
              {t.createProject}
            </button>
            <label className="file">
              {t.import}
              <input
                type="file"
                accept="application/json,.json"
                onChange={(event) => {
                  const file = event.target.files?.[0];
                  if (file) props.onImport(file);
                  event.target.value = "";
                }}
              />
            </label>
          </div>
          {props.home.projects.length === 0 && <p className="quiet">{t.noProjects}</p>}
          <div className="project-list">
            {props.home.projects.map((project) => (
              <div key={project.id} className="project-row">
                <button type="button" className="project-card" onClick={() => props.onOpenProject(project.id)}>
                  <strong>{project.name}</strong>
                  <span>{verdict(project, t.noRun, t.firstSaturates, t.noneSaturated, locale)}</span>
                </button>
                <button type="button" className="icon" onClick={() => props.onDelete(project.id)} aria-label={t.deleteNamed(project.name)}>
                  ×
                </button>
              </div>
            ))}
          </div>
          <p className="kicker bases-kicker">{t.bases}</p>
          <p className="quiet">{t.basesLead}</p>
          <div className="bases">
            {props.templates.filter((design) => design.family !== "aws").map((design) => (
              <button key={design.slug} type="button" onClick={() => props.onOpenBase(design)}>
                {design.name}
              </button>
            ))}
          </div>
          <p className="kicker bases-kicker">{t.awsTitle}</p>
          <p className="quiet">{t.awsLead}</p>
          <div className="bases">
            {props.templates.filter((design) => design.family === "aws").map((design) => (
              <button key={design.slug} type="button" onClick={() => props.onOpenBase(design)}>
                {design.name}
              </button>
            ))}
          </div>
        </section>
      </div>
    </main>
  );
}

function verdict(
  project: HomeProject,
  none: string,
  saturates: (name: string) => string,
  clear: string,
  locale: string,
) {
  if (!project.run) return none;
  const when = formatWhen(project.run.updated_at, locale);
  const what = project.run.bottleneck ? saturates(project.run.bottleneck) : clear;
  return when ? `${when} · ${what}` : what;
}
