import json
from urllib.parse import quote
from fastapi import FastAPI, File, Form, UploadFile, HTTPException
from fastapi.responses import Response, RedirectResponse
try:
    from mapmaker import render
    ERROR = ""
except Exception:
    import traceback
    ERROR = traceback.format_exc()
    render = None

app = FastAPI()

@app.get("/api/health")
def health():
    return {"ok": not ERROR, "error": ERROR}

@app.get("/")
def home():
    return RedirectResponse("/index.html")

@app.post("/api/map")
def make_map(file: UploadFile = File(...), aoi: UploadFile | None = File(None),
             title: str = Form("Map title"), subtitle: str = Form(""), author: str = Form(""),
             credits: str = Form(""), writeup: str = Form(""), legend_title: str = Form("Legend"),
             field: str = Form(""), nodata: str = Form(""), orientation: str = Form("portrait"),
             colors: str = Form("{}"), fmt: str = Form("png"), preview: bool = Form(False)):
    data = file.file.read()
    area = (aoi.filename, aoi.file.read()) if aoi and aoi.filename else None
    if len(data) + len(area[1] if area else b"") > 4_000_000:
        raise HTTPException(413, "Files are over 4 MB together.")
    if fmt not in ("png", "pdf"):
        raise HTTPException(400, "Format must be png or pdf.")
    if not preview and not writeup.strip():
        raise HTTPException(400, "Fill in 'About this map' before downloading.")
    try:
        out, warns, classes = render(file.filename, data, title, subtitle, author, credits, writeup,
            legend_title, field, float(nodata) if nodata else None, fmt, 80 if preview else 200,
            area, orientation, json.loads(colors))
    except Exception as e:
        raise HTTPException(400, str(e))
    if len(out) > 4_400_000:
        raise HTTPException(413, "The map is too large to send. Try PDF or a simpler layer.")
    return Response(out, media_type="image/png" if fmt == "png" else "application/pdf", headers={
        "X-Warnings": quote("; ".join(warns)[:500]), "X-Classes": quote(json.dumps(classes[:30]))})

# Serves public/ when running locally (Vercel serves it itself)
import os
from fastapi.staticfiles import StaticFiles
if os.path.isdir("public"):
    app.mount("/", StaticFiles(directory="public"))
