from functools import lru_cache
from pathlib import Path
import os
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, Response, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .workflow import Session,rolling_DEFAULT_INPUT,rolling_DEFAULT_CLOCK
from .profile import rolling_TITLE,rolling_ROLE,rolling_DOCUMENT,rolling_OUTCOME,rolling_UNIT,rolling_ACTION,rolling_HOLD,rolling_BASE_CAPACITY,rolling_CAPACITY_LABEL,rolling_AREA_NAMES,rolling_BRIEF
from .maintenance_permit.service import rolling_ReceiptStore, rolling_export_plan, rolling_verify_receipt_chain, rolling_signed_batch_totals, rolling_signed_review_queue
from .maintenance_permit.contracts import rolling_ReplayConflict, rolling_StalePlan
from .measurement_uncertainty.service import rolling_coerce_profile
from .measurement_uncertainty.contracts import rolling_FIELD_KEYS, rolling_FIELD_LIMITS

app = FastAPI(title=rolling_TITLE,description=rolling_BRIEF,version='1.0.0')
rolling_WEB = Path(__file__).with_name('web')
app.mount('/assets',StaticFiles(directory=rolling_WEB),name='assets')

class rolling_UncertaintyInput(BaseModel):
    rms_band: float = Field(default=0.0, ge=0.0, le=rolling_FIELD_LIMITS[0])
    oil_heat: float = Field(default=0.0, ge=0.0, le=rolling_FIELD_LIMITS[1])
    strip_speed: float = Field(default=0.0, ge=0.0, le=rolling_FIELD_LIMITS[2])
    run_hours: float = Field(default=0.0, ge=0.0, le=rolling_FIELD_LIMITS[3])

    def profile(self):
        return rolling_coerce_profile({key: getattr(self, key) for key in rolling_FIELD_KEYS})

class rolling_Scenario(BaseModel):
    capacity: int = Field(default=rolling_BASE_CAPACITY, strict=True, ge=0, le=5000)
    unavailable: list[str] = Field(default_factory=list, max_length=3)
    uncertainty: rolling_UncertaintyInput = Field(default_factory=rolling_UncertaintyInput)

class rolling_Issue(rolling_Scenario):
    fingerprint: str = Field(min_length=64,max_length=64)
    key: str = Field(min_length=4,max_length=96)
    operator: str = Field(min_length=1,max_length=64)
    expected_revision: int = Field(ge=0)

@lru_cache(maxsize=3)
def rolling_from_disk(source,clock,source_mtime,clock_mtime):
    return Session(source,clock)


def current():
    try:
        source = Path(os.environ.get('BATCH_SOURCE',rolling_DEFAULT_INPUT))
        clock = Path(os.environ.get('BATCH_CLOCK',rolling_DEFAULT_CLOCK))
        return rolling_from_disk(source,clock,source.stat().st_mtime_ns,clock.stat().st_mtime_ns)
    except (OSError,ValueError) as rolling_error:
        raise HTTPException(status_code=422,detail=str(rolling_error)) from rolling_error


def rolling_storage():
    rolling_destination = Path(os.environ.get('DECISION_LOG','state/receipts.db'))
    rolling_destination.parent.mkdir(parents=True,exist_ok=True)
    return rolling_ReceiptStore(rolling_destination)


def rolling_preview(session,scenario):
    try:
        return session.document(scenario.capacity,scenario.unavailable,scenario.uncertainty.profile())
    except ValueError as rolling_error:
        raise HTTPException(status_code=422,detail=str(rolling_error)) from rolling_error

@app.get('/',response_class=HTMLResponse,include_in_schema=False)
def rolling_workbench():
    return (rolling_WEB/'index.html').read_text(encoding='utf-8')

@app.get('/health')
def rolling_health():
    return {'status':'ok','project':'millbearing'}

@app.get('/api/catalog')
def rolling_catalog():
    return {'title':rolling_TITLE,'role':rolling_ROLE,'document':rolling_DOCUMENT,'outcome':rolling_OUTCOME,'unit':rolling_UNIT,'action':rolling_ACTION,
            'hold':rolling_HOLD,'capacity':rolling_BASE_CAPACITY,'capacity_label':rolling_CAPACITY_LABEL,'areas':rolling_AREA_NAMES,'brief':rolling_BRIEF}

@app.get('/api/plan')
def rolling_active_plan():
    report = current().document()
    rolling_latest = rolling_storage().latest()
    return {'report':report,'revision':rolling_latest.revision if rolling_latest else 0}

@app.post('/api/preview')
def scenario(request:rolling_Scenario):
    session = current()
    profile = request.uncertainty.profile()
    return {'report':rolling_preview(session,request),
            'comparison':session.difference(request.capacity,request.unavailable,profile)}

@app.get('/api/records/{reference}')
def rolling_record(reference:str,
                   rms_band:Annotated[float,Query(ge=0,le=rolling_FIELD_LIMITS[0])]=0.,
                   oil_heat:Annotated[float,Query(ge=0,le=rolling_FIELD_LIMITS[1])]=0.,
                   strip_speed:Annotated[float,Query(ge=0,le=rolling_FIELD_LIMITS[2])]=0.,
                   run_hours:Annotated[float,Query(ge=0,le=rolling_FIELD_LIMITS[3])]=0.):
    try:
        profile = rolling_coerce_profile({'rms_band':rms_band,'oil_heat':oil_heat,
                                          'strip_speed':strip_speed,'run_hours':run_hours})
        return current().explain(reference,profile)
    except KeyError as rolling_error:
        raise HTTPException(status_code=404,detail='本批没有该单据') from rolling_error

@app.get('/api/evidence')
def rolling_evidence():
    return current().evidence()

@app.get('/api/diagnostics')
def rolling_diagnostics():
    return current().diagnostics()

@app.get('/api/rejections')
def rolling_rejections():
    return {'rows':current().rejection_manifest()}

@app.get('/api/export')
def rolling_file_export(capacity:Annotated[int,Query(ge=0,le=5000)]=rolling_BASE_CAPACITY,
                unavailable:Annotated[list[str] | None,Query()]=None,
                rms_band:Annotated[float,Query(ge=0,le=rolling_FIELD_LIMITS[0])]=0.,
                oil_heat:Annotated[float,Query(ge=0,le=rolling_FIELD_LIMITS[1])]=0.,
                strip_speed:Annotated[float,Query(ge=0,le=rolling_FIELD_LIMITS[2])]=0.,
                run_hours:Annotated[float,Query(ge=0,le=rolling_FIELD_LIMITS[3])]=0.):
    profile = rolling_coerce_profile({'rms_band':rms_band,'oil_heat':oil_heat,
                                      'strip_speed':strip_speed,'run_hours':run_hours})
    try:
        key,plan,_ = current().preview(capacity,unavailable or (),profile)
    except ValueError as rolling_error:
        raise HTTPException(status_code=422,detail=str(rolling_error)) from rolling_error
    rolling_file = rolling_export_plan(plan,key)
    return Response(rolling_file.contents,media_type='text/csv; charset=utf-8',headers={
        'Content-Disposition':f'attachment; filename="{rolling_file.filename}"','X-Content-SHA256':rolling_file.sha256})

@app.post('/api/issue')
def rolling_issue(request:rolling_Issue):
    report = rolling_preview(current(),request)
    if report['fingerprint']!=request.fingerprint:
        raise HTTPException(status_code=409,detail='预览已变更，请重算后签发')
    try:
        rolling_entry,rolling_created = rolling_storage().publish(request.key,request.operator,request.expected_revision,report)
    except (rolling_StalePlan,rolling_ReplayConflict) as rolling_error:
        raise HTTPException(status_code=409,detail=str(rolling_error)) from rolling_error
    except ValueError as rolling_error:
        raise HTTPException(status_code=422,detail=str(rolling_error)) from rolling_error
    return JSONResponse(rolling_entry.public(),status_code=201 if rolling_created else 200)

@app.get('/api/issued')
def rolling_signed_index():
    rolling_book = rolling_storage()
    return {'history':rolling_book.timeline(),'integrity':rolling_verify_receipt_chain(rolling_book)}

@app.get('/api/issued/{revision}/review')
def rolling_signed_review(revision:int):
    rolling_tasks=rolling_signed_review_queue(rolling_storage(),revision)
    if rolling_tasks is None:
        raise HTTPException(status_code=404,detail='签发版本不存在')
    return {'review':rolling_tasks}

@app.get('/api/issued/{revision}/totals')
def rolling_signed_totals(revision:int):
    rolling_result=rolling_signed_batch_totals(rolling_storage(),revision)
    if rolling_result is None:
        raise HTTPException(status_code=404,detail='签发版本不存在')
    return rolling_result

@app.get('/api/issued/{revision}')
def rolling_signed_revision(revision:int):
    rolling_result=rolling_storage().revision(revision)
    if rolling_result is None:
        raise HTTPException(status_code=404,detail='签发版本不存在')
    return rolling_result.public()
