"""Serve the analyst workspace and its same-origin JSON API."""

import logging

import mysql.connector
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend import (
    analytics,
    behaviour,
    comparisons,
    customers,
    insights,
    reports,
    reviews,
    uploads,
)
from backend.db import ROOT, one, transaction

app = FastAPI(title="Reversal Desk")


for module in (analytics, customers, reports, reviews, uploads, comparisons, behaviour, insights):
    app.include_router(module.router)


@app.exception_handler(mysql.connector.Error)
async def database_error(request: Request, error):
    if error.errno == 1062:
        return JSONResponse(
            {"detail": "That record already exists. Open the existing record to edit it."},
            status_code=409,
        )
    if error.errno in (1213, 1205):
        return JSONResponse(
            {"detail": "Another edit is in progress. Retry your change."}, status_code=409
        )
    logging.getLogger("uvicorn.error").error("MySQL error %s on %s", error.errno, request.url.path)
    return JSONResponse(
        {"detail": "The database could not complete this request. Check MySQL and retry."},
        status_code=503,
    )


@app.get("/api/health")
def health():
    with transaction() as cur:
        return {"status": "ready", "database": one(cur, "SELECT DATABASE() AS name")["name"]}


@app.get("/", include_in_schema=False)
@app.get("/index.html", include_in_schema=False)
def home():
    return FileResponse(ROOT / "static/index.html")


@app.get("/reports.html", include_in_schema=False)
def report_page():
    return FileResponse(ROOT / "static/reports.html")


app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
