from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

from app.catalog import apply_fix, find_blueprint, incidents, kinds, templates
from app.copybook import normalize, text
from app.engine import step
from app.schemas import Design, StepRequest
from app.store import create_design, delete_design, get_design, init_db, list_designs, update_design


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
    return result


@app.post("/api/designs/apply-fix")
def fix_design(design: Design):
    return apply_fix(design).model_dump()
