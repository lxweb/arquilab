from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

from app.catalog import apply_fix, find_blueprint, incidents, kinds, study_slugs, templates
from app.copybook import normalize, text
from app.cost import estimate
from app.engine import step
from app.experiments import compare, ramp, settle, sweep, verdict
from app.iac import bundle
from app.schemas import Design, OpenRequest, RunReport, StepRequest, SweepRequest
from app.store import (
    clear_resume,
    create_design,
    delete_design,
    get_design,
    get_resume,
    init_db,
    list_designs,
    list_marks,
    list_runs,
    mark_study,
    save_run,
    set_resume,
    update_design,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Arquilab", version="0.1.0", redirect_slashes=False, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "arquilab"}


def _lang(request: Request) -> str:
    return normalize(request.query_params.get("lang") or request.headers.get("accept-language"))


@app.get("/api/catalog")
def catalog(request: Request):
    return [item.model_dump() for item in kinds(_lang(request))]


@app.get("/api/templates")
def list_templates(request: Request):
    return [item.model_dump() for item in templates(_lang(request))]


@app.get("/api/incidents")
def list_incidents(request: Request):
    return [item.model_dump() for item in incidents(_lang(request))]


def _home(lang: str) -> dict:
    marks = list_marks()
    study = [
        {"slug": design.slug, "name": design.name, "status": marks.get(design.slug or "", "new")}
        for design in incidents(lang)
    ]
    runs = list_runs()
    projects = []
    for design in list_designs():
        projects.append(
            {
                "id": design.id,
                "name": design.name,
                "updated_at": design.updated_at,
                "run": runs.get(design.id or ""),
            }
        )
    return {"resume": _resume(lang), "study": study, "projects": projects}


def _resume(lang: str) -> dict | None:
    row = get_resume()
    if row is None:
        return None
    kind, ref = row["kind"], row["ref"]
    if kind == "project":
        design = get_design(ref)
        if design is None:
            clear_resume()
            return None
        return {"kind": "project", "ref": ref, "name": design.name}
    design = find_blueprint(ref, lang)
    if design is None or (kind == "study" and ref not in study_slugs()):
        clear_resume()
        return None
    return {"kind": kind, "ref": ref, "name": design.name}


@app.get("/api/home")
def home(request: Request):
    return _home(_lang(request))


@app.post("/api/open")
def open_place(body: OpenRequest, request: Request):
    lang = _lang(request)
    copy = text(lang)
    if body.kind == "study":
        if body.ref not in study_slugs():
            raise HTTPException(status_code=404, detail=copy["missing_blueprint"])
        mark_study(body.ref, "started")
    elif body.kind == "project":
        if get_design(body.ref) is None:
            raise HTTPException(status_code=404, detail=copy["missing_design"])
    elif find_blueprint(body.ref, lang) is None or body.ref in study_slugs():
        raise HTTPException(status_code=404, detail=copy["missing_blueprint"])
    set_resume(body.kind, body.ref)
    return _home(lang)


@app.post("/api/study/{slug}/resolve")
def resolve_study(slug: str, request: Request):
    lang = _lang(request)
    if slug not in study_slugs():
        raise HTTPException(status_code=404, detail=text(lang)["missing_blueprint"])
    mark_study(slug, "resolved")
    return _home(lang)


@app.put("/api/designs/{design_id}/run")
def put_run(design_id: str, report: RunReport, request: Request):
    if get_design(design_id) is None:
        raise HTTPException(status_code=404, detail=text(_lang(request))["missing_design"])
    return save_run(design_id, report.bottleneck, report.error_rate, report.p95_ms)


@app.get("/api/blueprints/{slug}")
def blueprint(slug: str, request: Request):
    lang = _lang(request)
    found = find_blueprint(slug, lang)
    if found is None:
        raise HTTPException(status_code=404, detail=text(lang)["missing_blueprint"])
    return found.model_dump()


@app.post("/api/designs")
def post_design(design: Design):
    return create_design(design).model_dump()


@app.get("/api/designs")
def get_designs():
    return [item.model_dump() for item in list_designs()]


@app.get("/api/designs/{design_id}")
def read_design(design_id: str, request: Request):
    found = get_design(design_id)
    if found is None:
        raise HTTPException(status_code=404, detail=text(_lang(request))["missing_design"])
    return found.model_dump()


@app.put("/api/designs/{design_id}")
def put_design(design_id: str, design: Design, request: Request):
    saved = update_design(design_id, design)
    if saved is None:
        raise HTTPException(status_code=404, detail=text(_lang(request))["missing_design"])
    return saved.model_dump()


@app.delete("/api/designs/{design_id}", status_code=204)
def remove_design(design_id: str, request: Request):
    if not delete_design(design_id):
        raise HTTPException(status_code=404, detail=text(_lang(request))["missing_design"])


@app.post("/api/simulate/step")
def simulate(body: StepRequest, request: Request):
    result = step(body.design, body.state, body.dt)
    result["model_note"] = text(_lang(request))["model_note"]
    result["verdict"] = verdict(body.design, result)
    return result


@app.post("/api/simulate/ramp")
def simulate_ramp(design: Design):
    return ramp(design)


@app.post("/api/simulate/sweep")
def simulate_sweep(body: SweepRequest):
    try:
        return sweep(body.design, body.knob, body.start, body.end, body.step, body.target_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/simulate/compare")
def simulate_compare(body: dict):
    before = Design.model_validate(body["before"])
    after = Design.model_validate(body["after"])
    return compare(before, settle(before), after, settle(after))


@app.post("/api/cost")
def design_cost(design: Design):
    return estimate(design)


@app.post("/api/export/iac")
def export_iac(design: Design):
    payload = bundle(design)
    return Response(content=payload, media_type="application/zip", headers={"Content-Disposition": "attachment; filename=arquilab-iac.zip"})


@app.post("/api/designs/apply-fix")
def fix_design(design: Design):
    return apply_fix(design).model_dump()
