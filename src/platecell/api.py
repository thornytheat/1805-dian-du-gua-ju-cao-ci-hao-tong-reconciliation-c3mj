from functools import lru_cache
from pathlib import Path
import os
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, Response, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .workflow import Session,plating_DEFAULT_INPUT,plating_DEFAULT_CLOCK
from .profile import plating_TITLE,plating_ROLE,plating_DOCUMENT,plating_OUTCOME,plating_UNIT,plating_ACTION,plating_HOLD,plating_BASE_CAPACITY,plating_CAPACITY_LABEL,plating_AREA_NAMES,plating_BRIEF
from .plating_issuebook.service import plating_ReceiptStore, plating_export_plan, plating_verify_receipt_chain, plating_signed_batch_totals, plating_signed_review_queue
from .plating_issuebook.contracts import plating_ReplayConflict, plating_StalePlan

app = FastAPI(title=plating_TITLE,description=plating_BRIEF,version='1.0.0')
plating_WEB = Path(__file__).with_name('web')
app.mount('/assets',StaticFiles(directory=plating_WEB),name='assets')

class plating_Scenario(BaseModel):
    capacity: int = Field(default=plating_BASE_CAPACITY, strict=True, ge=0, le=5000)
    unavailable: list[str] = Field(default_factory=list, max_length=3)

class plating_Issue(plating_Scenario):
    fingerprint: str = Field(min_length=64,max_length=64)
    key: str = Field(min_length=4,max_length=96)
    operator: str = Field(min_length=1,max_length=64)
    expected_revision: int = Field(ge=0)

@lru_cache(maxsize=3)
def plating_from_disk(source,clock,source_mtime,clock_mtime):
    return Session(source,clock)


def current():
    try:
        source = Path(os.environ.get('BATCH_SOURCE',plating_DEFAULT_INPUT))
        clock = Path(os.environ.get('BATCH_CLOCK',plating_DEFAULT_CLOCK))
        return plating_from_disk(source,clock,source.stat().st_mtime_ns,clock.stat().st_mtime_ns)
    except (OSError,ValueError) as plating_error:
        raise HTTPException(status_code=422,detail=str(plating_error)) from plating_error


def plating_storage():
    plating_destination = Path(os.environ.get('DECISION_LOG','state/receipts.db'))
    plating_destination.parent.mkdir(parents=True,exist_ok=True)
    return plating_ReceiptStore(plating_destination)


def plating_preview(session,scenario):
    try:
        return session.document(scenario.capacity,scenario.unavailable)
    except ValueError as plating_error:
        raise HTTPException(status_code=422,detail=str(plating_error)) from plating_error

@app.get('/',response_class=HTMLResponse,include_in_schema=False)
def plating_workbench():
    return (plating_WEB/'index.html').read_text(encoding='utf-8')

@app.get('/health')
def plating_health():
    return {'status':'ok','project':'platecell'}

@app.get('/api/catalog')
def plating_catalog():
    return {'title':plating_TITLE,'role':plating_ROLE,'document':plating_DOCUMENT,'outcome':plating_OUTCOME,'unit':plating_UNIT,'action':plating_ACTION,
            'hold':plating_HOLD,'capacity':plating_BASE_CAPACITY,'capacity_label':plating_CAPACITY_LABEL,'areas':plating_AREA_NAMES,'brief':plating_BRIEF}

@app.get('/api/plan')
def plating_active_plan():
    report = current().document()
    plating_latest = plating_storage().latest()
    return {'report':report,'revision':plating_latest.revision if plating_latest else 0}

@app.post('/api/preview')
def scenario(request:plating_Scenario):
    session = current()
    return {'report':plating_preview(session,request),'comparison':session.difference(request.capacity,request.unavailable)}

@app.get('/api/records/{reference}')
def plating_record(reference:str):
    try:
        return current().explain(reference)
    except KeyError as plating_error:
        raise HTTPException(status_code=404,detail='本批没有该单据') from plating_error

@app.get('/api/evidence')
def plating_evidence():
    return current().evidence()

@app.get('/api/diagnostics')
def plating_diagnostics():
    return current().diagnostics()

@app.get('/api/rejections')
def plating_rejections():
    return {'rows':current().rejection_manifest()}

@app.get('/api/export')
def plating_file_export(capacity:Annotated[int,Query(ge=0,le=5000)]=plating_BASE_CAPACITY,
                unavailable:Annotated[list[str] | None,Query()]=None):
    try:
        key,plan,_ = current().preview(capacity,unavailable or ())
    except ValueError as plating_error:
        raise HTTPException(status_code=422,detail=str(plating_error)) from plating_error
    plating_file = plating_export_plan(plan,key)
    return Response(plating_file.contents,media_type='text/csv; charset=utf-8',headers={
        'Content-Disposition':f'attachment; filename="{plating_file.filename}"','X-Content-SHA256':plating_file.sha256})

@app.post('/api/issue')
def plating_issue(request:plating_Issue):
    report = plating_preview(current(),request)
    if report['fingerprint']!=request.fingerprint:
        raise HTTPException(status_code=409,detail='预览已变更，请重算后签发')
    try:
        plating_entry,plating_created = plating_storage().publish(request.key,request.operator,request.expected_revision,report)
    except (plating_StalePlan,plating_ReplayConflict) as plating_error:
        raise HTTPException(status_code=409,detail=str(plating_error)) from plating_error
    except ValueError as plating_error:
        raise HTTPException(status_code=422,detail=str(plating_error)) from plating_error
    return JSONResponse(plating_entry.public(),status_code=201 if plating_created else 200)

@app.get('/api/issued')
def plating_signed_index():
    plating_book = plating_storage()
    return {'history':plating_book.timeline(),'integrity':plating_verify_receipt_chain(plating_book)}

@app.get('/api/issued/{revision}/review')
def plating_signed_review(revision:int):
    plating_tasks=plating_signed_review_queue(plating_storage(),revision)
    if plating_tasks is None:
        raise HTTPException(status_code=404,detail='签发版本不存在')
    return {'review':plating_tasks}

@app.get('/api/issued/{revision}/totals')
def plating_signed_totals(revision:int):
    plating_result=plating_signed_batch_totals(plating_storage(),revision)
    if plating_result is None:
        raise HTTPException(status_code=404,detail='签发版本不存在')
    return plating_result

@app.get('/api/issued/{revision}')
def plating_signed_revision(revision:int):
    plating_result=plating_storage().revision(revision)
    if plating_result is None:
        raise HTTPException(status_code=404,detail='签发版本不存在')
    return plating_result.public()
