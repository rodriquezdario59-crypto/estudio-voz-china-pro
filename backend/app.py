import os
import shutil
import uuid
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from backend.motores import (
    obtener_ram_libre_gb,
    generar_con_kokoro,
    generar_con_edge,
    clonar_y_adaptar_voz,
    editar_audio_ffmpeg,
    CARPETA_SALIDAS,
)

app = FastAPI(title="Estudio Voz China Pro")

CARPETA_SUBIDAS = "subidas"
os.makedirs(CARPETA_SUBIDAS, exist_ok=True)
os.makedirs(CARPETA_SALIDAS, exist_ok=True)
os.makedirs("static", exist_ok=True)

app.mount("/salidas", StaticFiles(directory=CARPETA_SALIDAS), name="salidas")

@app.get("/", response_class=HTMLResponse)
async def inicio():
    with open("static/index.html", "r", encoding="utf-8") as f:
        return f.read()

@app.get("/api/estado")
async def estado_sistema():
    return {
        "ram_libre_gb": obtener_ram_libre_gb(),
        "motores": ("kokoro-82m", "edge-neural", "clon-ffmpeg"),
    }

@app.post("/api/generar")
async def api_generar_voz(
    texto: str = Form(...),
    motor: str = Form("kokoro"),
    voz: str = Form("ef_dora"),
    velocidad: float = Form(1.0),
):
    if not texto.strip():
        raise HTTPException(status_code=400, detail="Escribe algún texto primero.")

    try:
        if motor == "kokoro":
            ruta = await generar_con_kokoro(texto, voz=voz, velocidad=velocidad)
        else:
            ruta = await generar_con_edge(texto, voz=voz, velocidad=velocidad)

        nombre_archivo = os.path.basename(ruta)
        return {"ok": True, "archivo": nombre_archivo, "url": f"/salidas/{nombre_archivo}"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al generar audio: {str(e)}")
@app.post("/api/clonar")
async def api_clonar_voz(
    texto: str = Form(...),
    consentimiento: bool = Form(False),
    voz_base: str = Form("ef_dora"),
    tono: float = Form(0.0),
    formante: float = Form(1.0),
    muestra: UploadFile = File(...),
):
    if not consentimiento:
        raise HTTPException(status_code=400, detail="Debes marcar la casilla de consentimiento ético.")
    if not texto.strip():
        raise HTTPException(status_code=400, detail="Escribe el texto que dirá la voz clonada.")

    ruta_muestra = os.path.join(CARPETA_SUBIDAS, f"muestra_{uuid.uuid4().hex[:6]}_{muestra.filename}")
    with open(ruta_muestra, "wb") as buffer:
        shutil.copyfileobj(muestra.file, buffer)

    try:
        ruta_base = await generar_con_kokoro(texto, voz=voz_base, velocidad=1.0)
        ruta_clon = clonar_y_adaptar_voz(ruta_base, ruta_muestra, tono_semitonos=tono, formante=formante)
        nombre_archivo = os.path.basename(ruta_clon)
        return {"ok": True, "archivo": nombre_archivo, "url": f"/salidas/{nombre_archivo}"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error en clonación: {str(e)}")

@app.post("/api/editar")
async def api_editar_audio(
    archivo: UploadFile = File(...),
    inicio: float = Form(0.0),
    fin: float = Form(0.0),
    velocidad: float = Form(1.0),
    tono: float = Form(0.0),
    normalizar: bool = Form(True),
    formato: str = Form("mp3"),
):
    ruta_in = os.path.join(CARPETA_SUBIDAS, f"in_{uuid.uuid4().hex[:6]}_{archivo.filename}")
    with open(ruta_in, "wb") as buffer:
        shutil.copyfileobj(archivo.file, buffer)

    try:
        ruta_out = editar_audio_ffmpeg(
            ruta_in, inicio=inicio, fin=fin, velocidad=velocidad, tono=tono, normalizar=normalizar, formato=formato
        )
        nombre_archivo = os.path.basename(ruta_out)
        return {"ok": True, "archivo": nombre_archivo, "url": f"/salidas/{nombre_archivo}"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al editar: {str(e)}")
