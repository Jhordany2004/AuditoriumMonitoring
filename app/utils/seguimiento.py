import numpy as np
from filterpy.kalman import KalmanFilter
from scipy.optimize import linear_sum_assignment
import time

class Seguimiento:
    def __init__(self):
        self.siguiente_id = 0
        self.personas_seguidas = {}  # {id: {'filtro': KalmanFilter, 'tiempo_sin_ver': int}}
        self.max_tiempo_sin_ver = 15  # Reducido de 30 a 15 frames
        self.umbral_distancia = 50  # Distancia máxima para considerar que es la misma persona
        self.umbral_confianza = 0.3  # Umbral de confianza para las predicciones
        self.tiempos_personas = {}  # {id: {'entrada': timestamp, 'salida': timestamp, 'permanencia': segundos}}
        self.ultimas_posiciones_y = {}  # {id: y}
        self.ingresos = 0
        self.salidas = 0
        self.linea_virtual = 70  # Porcentaje Y de la línea virtual (igual que división de sectores)

    def crear_filtro_kalman(self, bbox):
        """
        Crea un filtro de Kalman para una nueva persona
        """
        filtro = KalmanFilter(dim_x=7, dim_z=4)  # [x, y, s, r, x', y', s'] donde s es el área y r es la relación de aspecto
        filtro.F = np.array([
            [1, 0, 0, 0, 1, 0, 0],
            [0, 1, 0, 0, 0, 1, 0],
            [0, 0, 1, 0, 0, 0, 1],
            [0, 0, 0, 1, 0, 0, 0],
            [0, 0, 0, 0, 1, 0, 0],
            [0, 0, 0, 0, 0, 1, 0],
            [0, 0, 0, 0, 0, 0, 1]
        ])
        filtro.H = np.array([
            [1, 0, 0, 0, 0, 0, 0],
            [0, 1, 0, 0, 0, 0, 0],
            [0, 0, 1, 0, 0, 0, 0],
            [0, 0, 0, 1, 0, 0, 0]
        ])
        
        # Ajustar matrices de covarianza para ser más conservador
        filtro.R[2:, 2:] *= 20.  # Aumentar incertidumbre en mediciones
        filtro.P[4:, 4:] *= 2000.  # Aumentar incertidumbre en velocidad
        filtro.P *= 20.  # Aumentar incertidumbre general
        filtro.Q[-1, -1] *= 0.05  # Aumentar incertidumbre en predicción
        filtro.Q[4:, 4:] *= 0.05  # Aumentar incertidumbre en velocidad

        # Convertir bbox a formato [x, y, s, r]
        x, y, w, h = bbox
        s = w * h
        r = w / float(h)
        
        # Inicializar el vector de estado con la forma correcta
        filtro.x = np.zeros((7, 1))
        filtro.x[:4] = np.array([[x], [y], [s], [r]])
        return filtro

    def actualizar(self, detecciones):
        """
        Actualiza el seguimiento con nuevas detecciones
        """
        # Si no hay personas seguidas, crear nuevas
        if len(self.personas_seguidas) == 0:
            for det in detecciones:
                self.personas_seguidas[self.siguiente_id] = {
                    'filtro': self.crear_filtro_kalman(det),
                    'tiempo_sin_ver': 0,
                    'confianza': 1.0  # Nueva persona tiene confianza máxima
                }
                self.siguiente_id += 1
            return self.personas_seguidas

        # Predecir nuevas posiciones
        predicciones = {}
        for id_persona, datos in self.personas_seguidas.items():
            filtro = datos['filtro']
            filtro.predict()
            
            # Reducir confianza con cada predicción
            datos['confianza'] *= 0.95
            
            # Solo usar predicciones con confianza suficiente
            if datos['confianza'] > self.umbral_confianza:
                predicciones[id_persona] = filtro.x[:4].flatten()
            else:
                # Marcar para eliminación si la confianza es muy baja
                datos['tiempo_sin_ver'] = self.max_tiempo_sin_ver

        # Calcular matriz de costos (distancia IoU)
        matriz_costos = np.zeros((len(self.personas_seguidas), len(detecciones)))
        for i, (id_persona, pred) in enumerate(predicciones.items()):
            for j, det in enumerate(detecciones):
                try:
                    distancia = self.calcular_distancia(pred, det)
                    if np.isnan(distancia) or np.isinf(distancia):
                        matriz_costos[i, j] = float('inf')
                    else:
                        matriz_costos[i, j] = distancia
                except:
                    matriz_costos[i, j] = float('inf')

        # Reemplazar valores infinitos con un valor grande pero finito
        matriz_costos[np.isinf(matriz_costos)] = 1e10

        try:
            # Asignar detecciones a personas existentes
            filas, cols = linear_sum_assignment(matriz_costos)
            asignaciones = []
            for i, j in zip(filas, cols):
                if matriz_costos[i, j] < self.umbral_distancia:
                    asignaciones.append((list(self.personas_seguidas.keys())[i], j))
        except:
            asignaciones = []

        # Actualizar personas existentes
        for id_persona, det_idx in asignaciones:
            filtro = self.personas_seguidas[id_persona]['filtro']
            filtro.update(self.convertir_bbox_a_z(detecciones[det_idx]))
            self.personas_seguidas[id_persona]['tiempo_sin_ver'] = 0
            self.personas_seguidas[id_persona]['confianza'] = 1.0  # Resetear confianza
            # Guardar última posición Y para cruce de línea (ya no se usa para ingresos/salidas)
            x, y, w, h = detecciones[det_idx]
            centro_y = y + h // 2
            self.ultimas_posiciones_y[id_persona] = centro_y

        # Crear nuevas personas para detecciones no asignadas
        detecciones_asignadas = set(det_idx for _, det_idx in asignaciones)
        for i, det in enumerate(detecciones):
            if i not in detecciones_asignadas:
                self.personas_seguidas[self.siguiente_id] = {
                    'filtro': self.crear_filtro_kalman(det),
                    'tiempo_sin_ver': 0,
                    'confianza': 1.0
                }
                # Guardar tiempo de entrada
                self.tiempos_personas[self.siguiente_id] = {'entrada': time.time(), 'salida': None, 'permanencia': None}
                # Guardar posición Y inicial
                x, y, w, h = det
                centro_y = y + h // 2
                self.ultimas_posiciones_y[self.siguiente_id] = centro_y
                self.ingresos += 1  # Contar ingreso por aparición
                self.siguiente_id += 1

        # Incrementar contador de tiempo sin ver
        ids_a_eliminar = []
        for id_persona, datos in self.personas_seguidas.items():
            if id_persona not in [id_p for id_p, _ in asignaciones]:
                datos['tiempo_sin_ver'] += 1
                if datos['tiempo_sin_ver'] > self.max_tiempo_sin_ver or datos['confianza'] < self.umbral_confianza:
                    ids_a_eliminar.append(id_persona)

        # Eliminar personas no vistas por mucho tiempo o con baja confianza
        for id_persona in ids_a_eliminar:
            # Guardar tiempo de salida y permanencia
            if id_persona in self.tiempos_personas and self.tiempos_personas[id_persona]['salida'] is None:
                self.tiempos_personas[id_persona]['salida'] = time.time()
                self.tiempos_personas[id_persona]['permanencia'] = self.tiempos_personas[id_persona]['salida'] - self.tiempos_personas[id_persona]['entrada']
                self.salidas += 1  # Contar salida real
            # Eliminar posición Y
            if id_persona in self.ultimas_posiciones_y:
                del self.ultimas_posiciones_y[id_persona]
            del self.personas_seguidas[id_persona]

        return self.personas_seguidas

    def calcular_distancia(self, pred, det):
        """
        Calcula la distancia IoU entre una predicción y una detección
        """
        x1, y1, s1, r1 = pred
        x2, y2, w2, h2 = det
        s2 = w2 * h2
        r2 = w2 / float(h2)

        # Verificar valores inválidos
        if np.isnan(x1) or np.isnan(y1) or np.isnan(s1) or np.isnan(r1) or \
           np.isnan(x2) or np.isnan(y2) or np.isnan(s2) or np.isnan(r2) or \
           s1 <= 0 or s2 <= 0 or r1 <= 0 or r2 <= 0:
            return float('inf')

        # Distancia euclidiana normalizada
        try:
            dist_pos = np.sqrt(((x1 - x2) ** 2 + (y1 - y2) ** 2) / (s1 + s2))
            dist_tam = np.sqrt(((s1 - s2) ** 2) / (s1 + s2))
            dist_forma = np.sqrt(((r1 - r2) ** 2) / (r1 + r2))
            
            # Verificar resultados inválidos
            if np.isnan(dist_pos) or np.isnan(dist_tam) or np.isnan(dist_forma) or \
               np.isinf(dist_pos) or np.isinf(dist_tam) or np.isinf(dist_forma):
                return float('inf')
                
            return dist_pos + dist_tam + dist_forma
        except:
            return float('inf')

    def convertir_bbox_a_z(self, bbox):
        """
        Convierte un bbox [x, y, w, h] al formato [x, y, s, r]
        """
        x, y, w, h = bbox
        s = w * h
        r = w / float(h)
        return np.array([[x], [y], [s], [r]])  # Retornar como array 2D

    def obtener_bboxes(self):
        """
        Obtiene los bboxes actuales de todas las personas seguidas
        """
        bboxes = {}
        for id_persona, datos in self.personas_seguidas.items():
            # Solo incluir personas con confianza suficiente
            if datos['confianza'] < self.umbral_confianza:
                continue
                
            filtro = datos['filtro']
            x, y, s, r = filtro.x[:4].flatten()  # Convertir a array 1D
            
            # Verificar si hay valores NaN o inválidos
            if np.isnan(x) or np.isnan(y) or np.isnan(s) or np.isnan(r) or s <= 0 or r <= 0:
                continue
                
            # Calcular dimensiones del bbox
            w = np.sqrt(s * r)
            h = s / w
            
            # Verificar si las dimensiones son válidas
            if np.isnan(w) or np.isnan(h) or w <= 0 or h <= 0:
                continue
                
            # Convertir a enteros solo si los valores son válidos
            try:
                bboxes[id_persona] = [
                    max(0, int(x)),
                    max(0, int(y)),
                    max(1, int(w)),
                    max(1, int(h))
                ]
            except (ValueError, OverflowError):
                continue
                
        return bboxes 

    def obtener_tiempos_personas(self):
        return self.tiempos_personas

    def obtener_ingresos_salidas(self):
        return {'ingresos': self.ingresos, 'salidas': self.salidas}

    def reset(self):
        """Reinicia todos los datos de seguimiento, IDs, ingresos y salidas."""
        self.siguiente_id = 0
        self.personas_seguidas = {}
        self.tiempos_personas = {}
        self.ultimas_posiciones_y = {}
        self.ingresos = 0
        self.salidas = 0 