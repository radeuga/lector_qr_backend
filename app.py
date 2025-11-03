from flask import Flask, request, jsonify
from flask_cors import CORS
import sqlite3
import os
import subprocess

app = Flask(__name__)
CORS(app)

# Ruta de la base de datos
DB_PATH = os.path.join(os.path.dirname(__file__), "database", "qr_data.db")

# ================================
# Inicialización de la base de datos
# ================================
def inicializar_bd():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS registros (
            codigo TEXT PRIMARY KEY,
            nombre TEXT,
            evento TEXT,
            qr_path TEXT,
            fecha_creacion TEXT,
            fecha_lectura TEXT,
            leido INTEGER DEFAULT 0
        )
    """)
    conn.commit()
    conn.close()

# ================================
# Rutas
# ================================
@app.route('/')
def home():
    return jsonify({"message": "Servidor lector_qr activo ✅"})

@app.route('/cargar_excel', methods=['GET'])
def cargar_excel():
    """Ejecuta el generador de códigos QR."""
    try:
        subprocess.run(["python", "utils/generate_qr.py"], check=True)
        return jsonify({"status": "success", "message": "Datos del Excel cargados y QRs generados correctamente ✅"})
    except subprocess.CalledProcessError as e:
        return jsonify({"status": "error", "message": f"Error ejecutando generate_qr.py: {str(e)}"}), 500

@app.route('/validar_qr', methods=['POST'])
def validar_qr():
    data = request.get_json()
    codigo = data.get('codigo')

    if not codigo:
        return jsonify({"error": "Debe proporcionar un código QR"}), 400

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT codigo, nombre, evento, leido, fecha_lectura FROM registros WHERE codigo = ?", (codigo,))
    registro = cur.fetchone()

    if registro:
        codigo, nombre, evento, leido, fecha_lectura = registro
        if leido == 0:
            cur.execute("""
                UPDATE registros
                   SET leido = 1,
                       fecha_lectura = datetime('now', 'localtime')
                 WHERE codigo = ?
            """, (codigo,))
            conn.commit()
            conn.close()
            return jsonify({
                "status": "success",
                "message": f"QR de {nombre} validado correctamente ✅",
                "codigo": codigo,
                "nombre": nombre,
                "evento": evento
            })
        else:
            conn.close()
            return jsonify({
                "status": "info",
                "message": f"El QR de {nombre} ({evento}) ya fue leído el {fecha_lectura}",
                "codigo": codigo,
                "nombre": nombre,
                "evento": evento
            }), 200
    else:
        conn.close()
        return jsonify({"status": "error", "message": "QR no encontrado ❌"}), 404

@app.route('/consultar_datos', methods=['GET'])
def consultar_datos():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT codigo, nombre, evento, leido, fecha_lectura FROM registros")
    registros = cur.fetchall()
    conn.close()

    data = [
        {"codigo": c, "nombre": n, "evento": e, "leido": bool(l), "fecha_lectura": f}
        for c, n, e, l, f in registros
    ]
    return jsonify({"status": "success", "data": data})

# ================================
# MAIN
# ================================
if __name__ == '__main__':
    inicializar_bd()
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port)