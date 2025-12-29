import cv2
import numpy as np

def aplicar_filtro_mapa_calor(frame, posiciones):
    """
    Aplica un filtro de mapa de calor suave sobre el frame usando las posiciones de las personas.
    posiciones: lista de diccionarios con 'x' y 'y' en porcentaje (0-100)
    """
    mapa_calor = np.zeros((frame.shape[0], frame.shape[1]), dtype=np.float32)
    for pos in posiciones:
        x = int(pos['x'] * frame.shape[1] / 100)
        y = int(pos['y'] * frame.shape[0] / 100)
        # Dibujar un círculo difuso y más grande en cada posición
        cv2.circle(mapa_calor, (x, y), radius=70, color=1.0, thickness=-1)
    # Desenfoque gaussiano fuerte para suavizar el mapa de calor
    mapa_calor = cv2.GaussianBlur(mapa_calor, (0, 0), sigmaX=45, sigmaY=45)
    # Normalizar el mapa de calor
    mapa_calor = np.clip(mapa_calor, 0, 1)
    mapa_calor = (mapa_calor * 255).astype(np.uint8)
    # Aplicar un colormap térmico
    mapa_calor_color = cv2.applyColorMap(mapa_calor, cv2.COLORMAP_JET)
    # Mezclar el mapa de calor con el frame original de forma más suave
    resultado = cv2.addWeighted(frame, 0.5, mapa_calor_color, 0.7, 0)
    return resultado
