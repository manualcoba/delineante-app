import cv2
import ezdxf
import numpy as np
from PIL import Image
import streamlit as st

st.set_page_config(
    page_title="Delineante Industrial — Croquis a DXF", layout="centered"
)
st.title("🛠️ Delineante Industrial Local — Croquis a DXF")
st.caption(
    "Procesamiento local 100% gratuito. Sin APIs externas ni errores de servidor."
)

archivo_imagen = st.file_uploader(
    "Sube la foto del croquis acotado:", type=["png", "jpg", "jpeg"]
)

if archivo_imagen is not None:
    # Cargar imagen
    file_bytes = np.asarray(bytearray(archivo_imagen.read()), dtype=uint8) if 'uint8' in locals() else np.frombuffer(archivo_imagen.read(), np.uint8)
    img_bgr = cv2.imdecode(file_bytes, cv2.IMREAD_COLOR)
    img_gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)

    st.subheader("1. Ajustes de Vectorización")
    col1, col2 = st.columns(2)
    with col1:
        umbral = st.slider(
            "Sensibilidad de Trazos (Umbral)", 10, 255, 120, step=5
        )
        escala_mm = st.number_input(
            "Milímetros por píxel (Escala)",
            value=1.0,
            step=0.1,
            format="%.2f",
        )
    with col2:
        simplificacion = st.slider(
            "Ajuste de Líneas (Tolerancia)", 0.5, 10.0, 2.0, step=0.5
        )
        min_longitud = st.slider(
            "Filtrar Ruido (Longitud mín. píxeles)", 5, 100, 15, step=5
        )

    # Procesamiento de imagen (Filtro Binarización)
    blurred = cv2.GaussianBlur(img_gray, (5, 5), 0)
    _, binary = cv2.threshold(blurred, umbral, 255, cv2.THRESH_BINARY_INV)

    # Limpieza de pequeñas motas/ruido
    kernel = np.ones((3, 3), np.uint8)
    binary = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel)

    # Detección de contornos / entidades vectoriales
    contours, hierarchy = cv2.findContours(
        binary, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE
    )

    # Vista previa visual de lo que se va a exportar a CAD
    preview = img_bgr.copy()

    # Documento CAD DXF
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 4  # Milímetros
    doc.header["$MEASUREMENT"] = 1
    msp = doc.modelspace()

    # Capas CAD
    doc.layers.add(name="01_CONTORNO", color=150)  # Azul
    doc.layers.add(name="02_DETALLE", color=3)  # Verde

    entidades_detectadas = 0

    h_img, w_img = img_gray.shape

    for cnt in contours:
        # Filtrar ruido por área / perímetro
        longitud = cv2.arcLength(cnt, True)
        if longitud < min_longitud:
            continue

        # Simplificar contornos a segmentos de recta (polígonos CAD)
        approx = cv2.approxPolyDP(cnt, simplificacion, True)

        # Convertir coordenadas de píxeles a CAD (eje Y invertido para CAD)
        puntos_cad = []
        for pt in approx:
            px, py = pt[0]
            # Convertir coordenadas a mm
            x_mm = float(px) * escala_mm
            y_mm = float(h_img - py) * escala_mm
            puntos_cad.append((x_mm, y_mm))

        if len(puntos_cad) >= 2:
            # Dibujar en CAD
            msp.add_lwpolyline(
                puntos_cad,
                close=True,
                dxfattribs={"layer": "01_CONTORNO"},
            )
            entidades_detectadas += 1

            # Dibujar en la vista previa de imagen (en verde)
            cv2.drawContours(preview, [approx], -1, (0, 255, 0), 2)

    # Mostrar vista previa
    st.image(
        cv2.cvtColor(preview, cv2.COLOR_BGR2RGB),
        caption=f"Vista Previa CAD ({entidades_detectadas} contornos detectados en verde)",
        use_container_width=True,
    )

    # Guardar archivo DXF
    salida_path = "plano_local.dxf"
    doc.saveas(salida_path)

    with open(salida_path, "rb") as file:
        st.download_button(
            label="📥 Descargar Plano CAD Profesional DXF (mm)",
            data=file,
            file_name="plano_industrial.dxf",
            mime="application/dxf",
        )

    st.success("¡Croquis vectorizado y convertido a DXF exitosamente!")
