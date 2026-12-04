import io
import zipfile
from typing import List
from fastapi import FastAPI, File, UploadFile, Form, HTTPException
from fastapi.responses import StreamingResponse, HTMLResponse
from pypdf import PdfReader, PdfWriter
from PIL import Image

app = FastAPI(
    title="YURIKO PDF.COM",
    description="Herramienta para unir, dividir, separar, rotar y convertir imágenes a PDF de manera local y sin conexión a internet.",
    version="1.1.0"
)

@app.get("/", response_class=HTMLResponse)
async def inicio():
    with open("index.html", "r", encoding="utf-8") as f:
        return f.read()

# 1. UNIR PDFs
@app.post("/api/unir")
async def unir_pdfs(archivos: List[UploadFile] = File(...)):
    writer = PdfWriter()
    for archivo in archivos:
        contenido = await archivo.read()
        reader = PdfReader(io.BytesIO(contenido))
        for pagina in reader.pages:
            writer.add_page(pagina)

    salida = io.BytesIO()
    writer.write(salida)
    salida.seek(0)
    return StreamingResponse(
        salida,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=unido.pdf"}
    )

# 2. DIVIDIR PDF (Extraer páginas específicas, ej: "1-3, 5")
@app.post("/api/extraer")
async def extraer_paginas(archivo: UploadFile = File(...), paginas: str = Form(...)):
    contenido = await archivo.read()
    reader = PdfReader(io.BytesIO(contenido))
    writer = PdfWriter()
    total = len(reader.pages)

    indices = parsear_rangos(paginas, total)
    for i in indices:
        writer.add_page(reader.pages[i])

    salida = io.BytesIO()
    writer.write(salida)
    salida.seek(0)
    return StreamingResponse(
        salida,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=extraido.pdf"}
    )

# 3. SEPARAR TODAS LAS PÁGINAS EN UN ZIP
@app.post("/api/separar-todo")
async def separar_todo(archivo: UploadFile = File(...)):
    contenido = await archivo.read()
    reader = PdfReader(io.BytesIO(contenido))
    zip_buffer = io.BytesIO()

    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for idx, pagina in enumerate(reader.pages):
            writer = PdfWriter()
            writer.add_page(pagina)
            pdf_bytes = io.BytesIO()
            writer.write(pdf_bytes)
            zf.writestr(f"pagina_{idx + 1}.pdf", pdf_bytes.getvalue())

    zip_buffer.seek(0)
    return StreamingResponse(
        zip_buffer,
        media_type="application/zip",
        headers={"Content-Disposition": "attachment; filename=paginas_separadas.zip"}
    )

# 4. ROTAR TODAS LAS PÁGINAS
@app.post("/api/rotar")
async def rotar_pdf(archivo: UploadFile = File(...), grados: int = Form(90)):
    contenido = await archivo.read()
    reader = PdfReader(io.BytesIO(contenido))
    writer = PdfWriter()

    for pagina in reader.pages:
        pagina.rotate(grados)
        writer.add_page(pagina)

    salida = io.BytesIO()
    writer.write(salida)
    salida.seek(0)
    return StreamingResponse(
        salida,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=rotado.pdf"}
    )

# 5. IMÁGENES A PDF
@app.post("/api/imagenes-a-pdf")
async def imagenes_a_pdf(archivos: List[UploadFile] = File(...)):
    imagenes_rgb = []
    for archivo in archivos:
        contenido = await archivo.read()
        try:
            img = Image.open(io.BytesIO(contenido))
            # Convertir PNG con transparencia o paletas a RGB con fondo blanco
            if img.mode in ("RGBA", "LA", "P"):
                fondo = Image.new("RGB", img.size, (255, 255, 255))
                if img.mode == "P":
                    img = img.convert("RGBA")
                fondo.paste(img, mask=img.split()[-1] if "A" in img.mode else None)
                img = fondo
            elif img.mode != "RGB":
                img = img.convert("RGB")
            imagenes_rgb.append(img)
        except Exception:
            raise HTTPException(status_code=400, detail=f"No se pudo procesar la imagen: {archivo.filename}")

    if not imagenes_rgb:
        raise HTTPException(status_code=400, detail="No se recibieron imágenes válidas.")

    salida = io.BytesIO()
    imagenes_rgb[0].save(
        salida,
        format="PDF",
        resolution=100.0,
        save_all=True,
        append_images=imagenes_rgb[1:]
    )
    salida.seek(0)
    return StreamingResponse(
        salida,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=imagenes_unidas.pdf"}
    )

def parsear_rangos(texto: str, max_paginas: int) -> List[int]:
    indices = []
    try:
        for parte in texto.split(","):
            parte = parte.strip()
            if "-" in parte:
                inicio, fin = map(int, parte.split("-"))
                for p in range(inicio, fin + 1):
                    if 1 <= p <= max_paginas:
                        indices.append(p - 1)
            else:
                p = int(parte)
                if 1 <= p <= max_paginas:
                    indices.append(p - 1)
    except ValueError:
        raise HTTPException(status_code=400, detail="Formato de páginas inválido. Usa ej: 1-3, 5")
    if not indices:
        raise HTTPException(status_code=400, detail="No se seleccionaron páginas válidas.")
    return indices