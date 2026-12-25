import os
import re
import uuid
import subprocess
import urllib.request
import psutil
import soundfile as sf
import numpy as np

CARPETA_MODELOS = "modelos"
CARPETA_SALIDAS = "salidas"
os.makedirs(CARPETA_MODELOS, exist_ok=True)
os.makedirs(CARPETA_SALIDAS, exist_ok=True)

_motor_actual = {"nombre": None, "instancia": None}

def obtener_ram_libre_gb() -> float:
    return round(psutil.virtual_memory().available / (1024 ** 3), 2)

def limpiar_memoria():
    global _motor_actual
    _motor_actual = {"nombre": None, "instancia": None}
    import gc
    gc.collect()

def dividir_texto_largo(texto: str, max_chars: int = 350) -> list[str]:
    oraciones = re.split(r'(?<=[.!?])\s+', texto.strip())
    bloques = []
    actual = ""
    for oracion in oraciones:
        if len(actual) + len(oracion) + 1 <= max_chars:
            actual = f"{actual} {oracion}".strip()
        else:
            if actual:
                bloques.append(actual)
            actual = oracion
    if actual:
        bloques.append(actual)
    return bloques or [texto.strip()]

def asegurar_modelos_kokoro():
    modelo_path = os.path.join(CARPETA_MODELOS, "kokoro-v1.0.onnx")
    voces_path = os.path.join(CARPETA_MODELOS, "voices-v1.0.bin")
    dominio = "https://" + "github.com"
    ruta = "/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
    url_modelo = f"{dominio}{ruta}/kokoro-v1.0.onnx"
    url_voces = f"{dominio}{ruta}/voices-v1.0.bin"

    if not os.path.exists(modelo_path):
        urllib.request.urlretrieve(url_modelo, modelo_path)
    if not os.path.exists(voces_path):
        urllib.request.urlretrieve(url_voces, voces_path)
    return modelo_path, voces_path
async def generar_con_kokoro(texto: str, voz: str = "ef_dora", velocidad: float = 1.0) -> str:
    from kokoro_onnx import Kokoro
    global _motor_actual

    if _motor_actual["nombre"] != "kokoro":
        limpiar_memoria()
        modelo_p, voces_p = asegurar_modelos_kokoro()
        _motor_actual = {"nombre": "kokoro", "instancia": Kokoro(modelo_p, voces_p)}

    kokoro = _motor_actual["instancia"]
    bloques = dividir_texto_largo(texto, max_chars=350)
    audios_combinados = []
    sample_rate = 24000
    lang = "es" if voz.startswith("e") else ("z" if voz.startswith("z") else "en-us")

    for bloque in bloques:
        samples, sr = kokoro.create(bloque, voice=voz, speed=velocidad, lang=lang)
        sample_rate = sr
        audios_combinados.append(samples)

    audio_final = np.concatenate(audios_combinados)
    ruta_wav = os.path.join(CARPETA_SALIDAS, f"kokoro_{uuid.uuid4().hex[:8]}.wav")
    sf.write(ruta_wav, audio_final, sample_rate)
    return ruta_wav

async def generar_con_edge(texto: str, voz: str = "es-VE-PaolaNeural", velocidad: float = 1.0) -> str:
    import edge_tts
    porcentaje = int((velocidad - 1.0) * 100)
    rate_str = f"{porcentaje:+d}%"
    ruta_mp3 = os.path.join(CARPETA_SALIDAS, f"neural_{uuid.uuid4().hex[:8]}.mp3")
    comunicador = edge_tts.Communicate(texto, voz, rate=rate_str)
    await comunicador.save(ruta_mp3)
    return ruta_mp3

def clonar_y_adaptar_voz(ruta_base: str, ruta_muestra: str, tono_semitonos: float = 0.0, formante: float = 1.0) -> str:
    ruta_salida = os.path.join(CARPETA_SALIDAS, f"clon_{uuid.uuid4().hex[:8]}.wav")
    factor_tono = 2 ** (tono_semitonos / 12.0)
    nueva_frec = int(44100 * factor_tono * formante)
    tempo = max(0.5, min(2.0, 1.0 / (factor_tono * formante)))
    filtro = f"asetrate={nueva_frec},aresample=44100,atempo={tempo},loudnorm"
    cmd = ["ffmpeg", "-y", "-i", ruta_base, "-af", filtro, ruta_salida]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return ruta_salida

def editar_audio_ffmpeg(
    ruta_entrada: str,
    inicio: float = 0.0,
    fin: float = 0.0,
    velocidad: float = 1.0,
    tono: float = 0.0,
    normalizar: bool = True,
    formato: str = "mp3"
) -> str:
    ruta_salida = os.path.join(CARPETA_SALIDAS, f"edit_{uuid.uuid4().hex[:8]}.{formato}")
    cmd = ["ffmpeg", "-y"]
    if inicio > 0:
        cmd.extend(["-ss", str(inicio)])
    cmd.extend(["-i", ruta_entrada])
    if fin > inicio and fin > 0:
        cmd.extend(["-to", str(fin)])

    filtros = []
    if tono != 0.0:
        factor = 2 ** (tono / 12.0)
        filtros.append(f"asetrate=44100*{factor},aresample=44100")
        velocidad = velocidad / factor

    velocidad = max(0.5, min(2.0, velocidad))
    if abs(velocidad - 1.0) > 0.01:
        filtros.append(f"atempo={velocidad}")
    if normalizar:
        filtros.append("loudnorm")
    if filtros:
        cmd.extend(["-af", ",".join(filtros)])
    if formato == "mp3":
        cmd.extend(["-b:a", "320k"])

    cmd.append(ruta_salida)
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return ruta_salida

def unir_audios_ffmpeg(rutas: list[str], formato: str = "mp3") -> str:
    lista_txt = os.path.join(CARPETA_SALIDAS, f"lista_{uuid.uuid4().hex[:6]}.txt")
    with open(lista_txt, "w", encoding="utf-8") as f:
        for r in rutas:
            f.write(f"file '{os.path.abspath(r)}'\n")
    ruta_salida = os.path.join(CARPETA_SALIDAS, f"unido_{uuid.uuid4().hex[:8]}.{formato}")
    cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lista_txt, ruta_salida]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    os.remove(lista_txt)
    return ruta_salida
