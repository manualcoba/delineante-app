import streamlit as st
import ezdxf
import cv2
import numpy as np
from PIL import Image

st.set_page_config(page_title="Delineante Industrial IA", layout="centered")
st.title("Delineante Industrial — Croquis a DXF (mm)")

archivo_imagen = st.file_uploader(
    "Sube la foto del croquis:", 
    type=["png", "jpg", "jpeg"]
)

if archivo_imagen is not None:
    imagen_pil = Image.open(archivo_imagen)
    st.image(imagen_pil, caption="Croquis cargado", use_container_width=True)
    
    if st.button("Generar Plano CAD (DXF)"):
        img_np = np.array(imagen_pil.convert('RGB'))
        gray = cv2.cvtColor(img_np, cv2.COLOR_RGB2GRAY)
        h_img, w_img = gray.shape

        blurred = cv2.GaussianBlur(gray, (5, 5), 0)
        thresh = cv2.adaptiveThreshold(
            blurred, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 15, 4
        )

        # Documento DXF en milímetros
        doc = ezdxf.new("R2010")
        doc.header['$INSUNITS'] = 4  # mm
        doc.header['$MEASUREMENT'] = 1
        msp = doc.modelspace()

        # Capas estándar
        capas = {
            "01_CONTORNO": 150,
            "02_DETALLE": 3,
            "04_COTAS": 1,
            "05_TEXTOS": 30
        }
        for nombre, color in capas.items():
            doc.layers.add(name=nombre, color=color)

        # Geometría
        contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for cnt in contours:
            if cv2.contourArea(cnt) < 100:
                continue
            approx = cv2.approxPolyDP(cnt, 0.02 * cv2.arcLength(cnt, True), True)
            puntos_cad = [(float(pt[0][0]), float(h_img - pt[0][1])) for pt in approx]
            if len(puntos_cad) >= 2:
                msp.add_lwpolyline(
                    puntos_cad, 
                    close=(len(puntos_cad) > 2), 
                    dxfattribs={"layer": "01_CONTORNO"}
                )

        salida_path = "plano_industrial.dxf"
        doc.saveas(salida_path)

        with open(salida_path, "rb") as file:
            st.download_button(
                label="📥 Descargar Plano DXF (mm)",
                data=file,
                file_name="plano_industrial.dxf",
                mime="application/dxf"
            )
        st.success("Plano generado en milímetros (mm).")
