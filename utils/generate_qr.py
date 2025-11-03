import os
import sqlite3
from datetime import datetime
import pandas as pd
import qrcode
from qrcode.constants import ERROR_CORRECT_H
from PIL import Image

# Rutas base
BASE_DIR = os.path.dirname(os.path.dirname(__file__))
EXCEL_PATH = os.path.join(BASE_DIR, "data", "input.xlsx")
DB_PATH = os.path.join(BASE_DIR, "database", "qr_data.db")

# Carpetas de salida
QR_RAW_FOLDER = os.path.join(BASE_DIR, "qrcodes", "raw")
QR_LABELED_FOLDER = os.path.join(BASE_DIR, "qrcodes", "labeled")
QR_BIG_FOLDER = os.path.join(BASE_DIR, "qrcodes", "big")

# Crear directorios si no existen
for folder in [QR_RAW_FOLDER, QR_LABELED_FOLDER, QR_BIG_FOLDER]:
    os.makedirs(folder, exist_ok=True)

def ensure_schema(conn):
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS registros (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            codigo TEXT UNIQUE,
            nombre TEXT,
            evento TEXT,
            qr_path TEXT,
            fecha_creacion TEXT,
            leido INTEGER DEFAULT 0,
            fecha_lectura TEXT
        )
    """)
    conn.commit()

def upsert_registro(cur, codigo, nombre, evento, path):
    cur.execute("SELECT id FROM registros WHERE codigo = ?", (codigo,))
    row = cur.fetchone()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if row:
        cur.execute("""
            UPDATE registros
               SET nombre = ?, evento = ?, qr_path = ?, fecha_creacion = ?
             WHERE codigo = ?
        """, (nombre, evento, path, now, codigo))
    else:
        cur.execute("""
            INSERT INTO registros (codigo, nombre, evento, qr_path, fecha_creacion)
            VALUES (?, ?, ?, ?, ?)
        """, (codigo, nombre, evento, path, now))

def build_payload(codigo, nombre, evento):
    return f"CODIGO:{codigo} | NOMBRE:{nombre} | EVENTO:{evento}"

def generate_qr(payload):
    qr = qrcode.QRCode(
        version=None,
        error_correction=ERROR_CORRECT_H,
        box_size=12,
        border=4
    )
    qr.add_data(payload)
    qr.make(fit=True)
    return qr.make_image(fill_color="black", back_color="white").convert("RGB")

def main():
    df = pd.read_excel(EXCEL_PATH)
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    ensure_schema(conn)

    for _, row in df.iterrows():
        codigo = str(row.get("codigo", "")).strip()
        nombre = str(row.get("nombre", "")).strip()
        evento = str(row.get("evento", "")).strip()

        if not codigo:
            continue

        payload = build_payload(codigo, nombre, evento)
        img = generate_qr(payload)
        path = os.path.join(QR_RAW_FOLDER, f"{codigo}.png")
        img.save(path, "PNG")

        upsert_registro(cur, codigo, nombre, evento, path)

    conn.commit()
    conn.close()
    print("✅ QR generados y base de datos actualizada.")

if __name__ == '__main__':
    main()