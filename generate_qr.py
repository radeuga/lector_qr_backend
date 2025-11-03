# generate_qr.py — versión robusta (raw + labeled + big)
import os
import sqlite3
from datetime import datetime

import pandas as pd
import qrcode
from qrcode.constants import ERROR_CORRECT_H
from PIL import Image, ImageDraw, ImageFont

# =========================
# CONFIGURACIÓN
# =========================
EXCEL_PATH = 'data/input.xlsx'
DB_PATH = 'data/database.db'

# Carpetas de salida
QR_RAW_FOLDER = 'qrs_raw'          # QR puro (para escanear)
QR_LABELED_FOLDER = 'qrs_labeled'  # QR con etiqueta (para imprimir)
QR_BIG_FOLDER = 'qrs_big'          # QR puro GRANDE (lectura fácil)

# Contenido DENTRO del QR:
#   "code" -> solo el código (máxima compatibilidad)
#   "pipe" -> "CODIGO:123 | NOMBRE:Juan Pérez"
#   "json" -> '{"codigo":"123","nombre":"Juan Pérez"}'
CONTENT_MODE = "pipe"  # <-- pon "pipe" si quieres que también esté el nombre

# Tamaños QR (puro estándar)
QR_BOX_SIZE = 14   # módulo más grande = más fácil de leer
QR_BORDER = 4

# Tamaños QR (versión GRANDE)
QR_BOX_SIZE_BIG = 20  # genera un PNG > 900px aprox
QR_BORDER_BIG = 4

# Etiqueta (para la imagen con texto)
SHOW_LABEL = True
LABEL_PADDING = 28
LABEL_SIDE_MARGIN = 24
FONT_SIZE = 24
FONT_PATH = "arial.ttf"  # si no existe, usa fuente por defecto


# =========================
# HELPERS
# =========================
def normalize_code(value) -> str:
    if pd.isna(value):
        return ''
    s = str(value).strip()
    if s.endswith('.0'):
        s = s[:-2]
    return s

def ensure_schema(conn: sqlite3.Connection):
    cur = conn.cursor()
    cur.execute(
        '''
        CREATE TABLE IF NOT EXISTS registros (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            codigo TEXT,
            nombre TEXT,
            qr_path TEXT,
            fecha_creacion TEXT,
            leido INTEGER DEFAULT 0,
            fecha_lectura TEXT
        )
        '''
    )
    conn.commit()

def upsert_registro(cur: sqlite3.Cursor, codigo: str, nombre: str, path: str):
    cur.execute("SELECT id FROM registros WHERE codigo = ?", (codigo,))
    row = cur.fetchone()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if row:
        cur.execute(
            """
            UPDATE registros
               SET nombre = ?,
                   qr_path = ?,
                   fecha_creacion = ?
             WHERE codigo = ?
            """,
            (nombre, path, now, codigo),
        )
        return 'updated'
    else:
        cur.execute(
            """
            INSERT INTO registros (codigo, nombre, qr_path, fecha_creacion)
            VALUES (?, ?, ?, ?)
            """,
            (codigo, nombre, path, now),
        )
        return 'inserted'

def build_payload(codigo: str, nombre: str) -> str:
    mode = CONTENT_MODE.lower()
    if mode == "json":
        return f'{{"codigo":"{codigo}","nombre":"{nombre}"}}'
    if mode == "pipe":
        return f"CODIGO:{codigo} | NOMBRE:{nombre}"
    return codigo  # "code"

def generate_qr_image(payload: str, box_size: int, border: int) -> Image.Image:
    qr = qrcode.QRCode(
        version=None,
        error_correction=ERROR_CORRECT_H,
        box_size=box_size,
        border=border
    )
    qr.add_data(payload)
    qr.make(fit=True)
    return qr.make_image(fill_color="black", back_color="white").convert("RGB")

def load_font() -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(FONT_PATH, FONT_SIZE)
    except Exception:
        return ImageFont.load_default()

def measure_text(text: str, font: ImageFont.FreeTypeFont) -> tuple[int, int]:
    tmp = Image.new("RGB", (10, 10))
    d = ImageDraw.Draw(tmp)
    l, t, r, b = d.textbbox((0, 0), text, font=font)
    return (r - l, b - t)

def render_labeled(qr_img: Image.Image, codigo: str, nombre: str) -> Image.Image:
    if not SHOW_LABEL:
        return qr_img
    font = load_font()
    qr_w, qr_h = qr_img.size
    line1 = f"CÓDIGO: {codigo}"
    line2 = f"NOMBRE: {nombre}" if nombre else ""

    w1, h1 = measure_text(line1, font)
    w2, h2 = (0, 0)
    if line2:
        w2, h2 = measure_text(line2, font)

    label_width = max(w1, w2) + 2 * LABEL_SIDE_MARGIN
    canvas_w = max(qr_w, label_width)
    canvas_h = qr_h + LABEL_PADDING + h1 + (h2 if line2 else 0) + LABEL_PADDING

    canvas = Image.new("RGB", (canvas_w, canvas_h), "white")
    draw = ImageDraw.Draw(canvas)

    # pegar QR centrado (sin reescalar)
    qr_x = (canvas_w - qr_w) // 2
    canvas.paste(qr_img, (qr_x, 0))

    # textos
    y = qr_h + LABEL_PADDING // 2
    x1 = (canvas_w - w1) // 2
    draw.text((x1, y), line1, fill="black", font=font)
    if line2:
        y += h1 + 6
        x2 = (canvas_w - w2) // 2
        draw.text((x2, y), line2, fill="black", font=font)

    return canvas


# =========================
# MAIN
# =========================
def main():
    os.makedirs('data', exist_ok=True)
    os.makedirs(QR_RAW_FOLDER, exist_ok=True)
    os.makedirs(QR_LABELED_FOLDER, exist_ok=True)
    os.makedirs(QR_BIG_FOLDER, exist_ok=True)

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    ensure_schema(conn)

    try:
        df = pd.read_excel(EXCEL_PATH)
    except FileNotFoundError:
        print("⚠️ No se encontró 'data/input.xlsx'.")
        conn.close()
        return

    required_cols = {'codigo', 'nombre'}
    if not required_cols.issubset(df.columns):
        print("⚠️ El Excel debe tener las columnas: 'codigo' y 'nombre'.")
        conn.close()
        return

    total = nuevos = actualizados = omitidos = 0

    for _, row in df.iterrows():
        codigo = normalize_code(row['codigo'])
        nombre = '' if pd.isna(row['nombre']) else str(row['nombre']).strip()
        if not codigo:
            print("⛔ Fila sin 'codigo' — se omite.")
            omitidos += 1
            continue

        payload = build_payload(codigo, nombre)

        try:
            # 1) QR puro estándar
            qr_img = generate_qr_image(payload, box_size=QR_BOX_SIZE, border=QR_BORDER)
            raw_filename = f"{codigo}_qr.png"
            raw_path = os.path.join(QR_RAW_FOLDER, raw_filename)
            qr_img.save(raw_path, format="PNG")

            # 2) QR con etiqueta (para imprimir)
            labeled_img = render_labeled(qr_img, codigo, nombre)
            labeled_filename = f"{codigo}_labeled.png"
            labeled_path = os.path.join(QR_LABELED_FOLDER, labeled_filename)
            labeled_img.save(labeled_path, format="PNG")

            # 3) QR puro GRANDE (para lectura facilísima)
            qr_big = generate_qr_image(payload, box_size=QR_BOX_SIZE_BIG, border=QR_BORDER_BIG)
            big_filename = f"{codigo}_big.png"
            big_path = os.path.join(QR_BIG_FOLDER, big_filename)
            qr_big.save(big_path, format="PNG")

        except Exception as e:
            print(f"❌ Error generando QR para código {codigo}: {e}")
            omitidos += 1
            continue

        # registrar ruta del QR puro estándar en la BD
        result = upsert_registro(cur, codigo, nombre, raw_path)
        if result == 'inserted':
            print(f"✅ Generado: {raw_filename} | {labeled_filename} | {big_filename}")
            nuevos += 1
        else:
            print(f"🔄 Actualizado: {raw_filename} | {labeled_filename} | {big_filename}")
            actualizados += 1

        total += 1

    conn.commit()
    conn.close()

    print("\n🎉 Proceso completado.")
    print(f"   Registros procesados: {total}")
    print(f"   Nuevos: {nuevos} | Actualizados: {actualizados} | Omitidos: {omitidos}")
    print(f"   Payload: {CONTENT_MODE}.  Escanear preferentemente desde '{QR_BIG_FOLDER}' o '{QR_RAW_FOLDER}'.")
    print(f"   Evita miniaturas: abre el PNG individual y acerca la cámara hasta llenar el cuadro.")
    

if __name__ == '__main__':
    main()