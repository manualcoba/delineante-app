import base64
import io
import json
import re
import ezdxf
import PIL.Image
import requests
import streamlit as st

st.set_page_config(page_title="Delineante Industrial IA", layout="centered")
st.title("Delineante Industrial IA — Croquis a DXF (mm)")

# Obtener API Key desde Streamlit Secrets
try:
    API_KEY = str(st.secrets["GEMINI_API_KEY"]).strip().replace('"', '').replace("'", "")
except Exception:
    st.error("Falta configurar 'GEMINI_API_KEY' en los Secrets de Streamlit.")
    API_KEY = ""

archivo_imagen = st.file_uploader(
    "Sube la foto del croquis acotado:", type=["png", "jpg", "jpeg"]
)

if archivo_imagen is not None and API_KEY:
    imagen_pil = PIL.Image.open(archivo_imagen)
    st.image(imagen_pil, caption="Croquis cargado", use_container_width=True)

    if st.button("🚀 Generar Plano CAD Profesional (DXF)"):
        with st.spinner("La IA está interpretando cotas, formas y geometría..."):
            try:
                buffered = io.BytesIO()
                imagen_pil.save(buffered, format="JPEG")
                img_b64 = base64.b64encode(buffered.getvalue()).decode("utf-8")

                prompt = """
                Actúa como un Delineante Industrial Senior experto en CAD técnico.
                Analiza la imagen del croquis o pieza industrial dibujada a mano.
                Tu tarea es extraer la geometría PARAMÉTRICA exacta para generar un dibujo CAD preciso en milímetros (mm).

                REGLAS CRÍTICAS DE DELINEACIÓN:
                1. PREVALENCIA DE COTA: Si una línea está dibujada torcida o corta pero hay un texto/cota que indica un valor (ej: "150"), la entidad CAD DEBE medir exactamente 150.0 mm.
                2. ORTOGONALIDAD: Los ángulos que parezcan rectos (90º) deben ser exactamente 90.0º.
                3. CAPAS:
                   - "01_CONTORNO": Perímetro principal y líneas exteriores visibles.
                   - "02_DETALLE": Aristas internas, vaciados, taladros.
                   - "04_COTAS": Líneas de cota y textos numéricos de medida.
                   - "05_TEXTOS": Anotaciones o nombres de partes.
                   - "10_EJES": Líneas de centro/ejes de simetría de círculos o piezas.

                Responde ÚNICAMENTE con un objeto JSON válido con la siguiente estructura, sin texto markdown alrededor:
                {
                  "lineas": [
                    {"x1": 0, "y1": 0, "x2": 100, "y2": 0, "capa": "01_CONTORNO"}
                  ],
                  "circulos": [
                    {"cx": 50, "cy": 50, "radio": 10, "capa": "02_DETALLE"}
                  ],
                  "rectangulos": [
                    {"x": 0, "y": 0, "ancho": 100, "alto": 50, "capa": "01_CONTORNO"}
                  ],
                  "textos": [
                    {"texto": "100 mm", "x": 50, "y": -10, "altura": 5, "capa": "04_COTAS"}
                  ]
                }
                """

                headers = {"Content-Type": "application/json"}
                payload = {
                    "contents": [{
                        "parts": [
                            {"text": prompt},
                            {"inline_data": {"mime_type": "image/jpeg", "data": img_b64}}
                        ]
                    }]
                }

                # Intento 1: API v1 estable
                url = f"https://generativelanguage.googleapis.com/v1/models/gemini-1.5-flash:generateContent?key={API_KEY}"
                res = requests.post(url, headers=headers, json=payload)

                # Intento 2: Fallback a gemini-2.5-flash si el anterior responde 404
                if res.status_code != 200:
                    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={API_KEY}"
                    res = requests.post(url, headers=headers, json=payload)

                res_data = res.json()

                if res.status_code != 200:
                    raise Exception(f"Error API ({res.status_code}): {res_data.get('error', {}).get('message', res.text)}")

                texto_respuesta = res_data["candidates"][0]["content"]["parts"][0]["text"]

                match_json = re.search(r"\{.*\}", texto_respuesta, re.DOTALL)
                if match_json:
                    data = json.loads(match_json.group(0))
                else:
                    data = json.loads(texto_respuesta)

                doc = ezdxf.new("R2010")
                doc.header["$INSUNITS"] = 4  # mm
                doc.header["$MEASUREMENT"] = 1
                msp = doc.modelspace()

                capas = {
                    "01_CONTORNO": 150,  # Azul
                    "02_DETALLE": 3,    # Verde
                    "04_COTAS": 1,      # Rojo
                    "05_TEXTOS": 30,    # Naranja
                    "10_EJES": 2        # Amarillo
                }
                for nombre, color in capas.items():
                    doc.layers.add(name=nombre, color=color)

                # Líneas
                for l in data.get("lineas", []):
                    msp.add_line(
                        (float(l["x1"]), float(l["y1"])),
                        (float(l["x2"]), float(l["y2"])),
                        dxfattribs={"layer": l.get("capa", "01_CONTORNO")}
                    )

                # Rectángulos
                for r in data.get("rectangulos", []):
                    x, y = float(r["x"]), float(r["y"])
                    w, h = float(r["ancho"]), float(r["alto"])
                    pts = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
                    msp.add_lwpolyline(
                        pts, close=True, dxfattribs={"layer": r.get("capa", "01_CONTORNO")}
                    )

                # Círculos
                for c in data.get("circulos", []):
                    msp.add_circle(
                        (float(c["cx"]), float(c["cy"])),
                        float(c["radio"]),
                        dxfattribs={"layer": c.get("capa", "02_DETALLE")}
                    )

                # Textos
                for t in data.get("textos", []):
                    msp.add_text(
                        str(t["texto"]),
                        height=float(t.get("altura", 3.5)),
                        dxfattribs={
                            "layer": t.get("capa", "05_TEXTOS"),
                            "insert": (float(t["x"]), float(t["y"]))
                        }
                    )

                salida_path = "plano_tecnico_ia.dxf"
                doc.saveas(salida_path)

                with open(salida_path, "rb") as file:
                    st.download_button(
                        label="📥 Descargar Plano CAD Profesional DXF (mm)",
                        data=file,
                        file_name="plano_industrial_ia.dxf",
                        mime="application/dxf"
                    )
                st.success("¡Croquis interpretado y convertido a CAD con éxito!")

            except Exception as e:
                st.error(f"Error procesando la imagen: {e}")
