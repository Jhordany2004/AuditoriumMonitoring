from datetime import datetime, timedelta
import numpy as np

class Estadisticas:
    def __init__(self):
        self.conteo_sectores = {
            'arriba_izquierda': 0,
            'arriba_derecha': 0,
            'abajo_izquierda': 0,
            'abajo_derecha': 0
        }
        self.total_frames = 0
        self.total_personas = 0
        self.capacidad_maxima = 80  # Capacidad máxima del espacio
        self.porcentajes_ocupacion = []
        self.historial_sectores = {
            'arriba_izquierda': [],
            'arriba_derecha': [],
            'abajo_izquierda': [],
            'abajo_derecha': []
        }
        self.ultima_actualizacion = datetime.now()
        self.historial_detecciones = []  # Lista de tuplas (timestamp, count)

    def actualizar_conteo_sectores(self, posiciones, ancho_frame, alto_frame):
        """Actualiza el conteo de personas por sector"""
        self.total_frames += 1
        
        # Reiniciar conteos
        for sector in self.conteo_sectores:
            self.conteo_sectores[sector] = 0

        # Contar personas en cada sector
        for pos in posiciones:
            x, y = pos['x'], pos['y']
            # División vertical 70/30
            if y < 70:  # Arriba (70%)
                if x < 50:  # Izquierda (50%)
                    self.conteo_sectores['arriba_izquierda'] += 1
                else:  # Derecha (50%)
                    self.conteo_sectores['arriba_derecha'] += 1
            else:  # Abajo (30%)
                if x < 50:  # Izquierda (50%)
                    self.conteo_sectores['abajo_izquierda'] += 1
                else:  # Derecha (50%)
                    self.conteo_sectores['abajo_derecha'] += 1

        # Actualizar historial
        for sector in self.conteo_sectores:
            self.historial_sectores[sector].append(self.conteo_sectores[sector])
            if len(self.historial_sectores[sector]) > 1000:  # Mantener solo las últimas 1000 mediciones
                self.historial_sectores[sector].pop(0)

    def actualizar_ocupacion(self, conteo_actual):
        """Actualiza las estadísticas de ocupación"""
        self.total_personas = conteo_actual
        porcentaje = (conteo_actual / self.capacidad_maxima) * 100
        self.porcentajes_ocupacion.append(porcentaje)
        
        # Mantener solo las últimas 1000 mediciones
        if len(self.porcentajes_ocupacion) > 1000:
            self.porcentajes_ocupacion.pop(0)

        # Actualizar historial de detecciones
        self.historial_detecciones.append((datetime.now(), conteo_actual))
        if len(self.historial_detecciones) > 1000:
            self.historial_detecciones.pop(0)

    def obtener_estadisticas(self):
        """Obtiene todas las estadísticas calculadas"""
        # Función auxiliar para manejar valores NaN
        def promedio_seguro(valores):
            if not valores:
                return 0
            promedio = np.mean(valores)
            return 0 if np.isnan(promedio) else promedio

        # Mapeo de sectores a nombres en español
        nombres_sectores = {
            'arriba_izquierda': 'Arriba Izquierda',
            'arriba_derecha': 'Arriba Derecha',
            'abajo_izquierda': 'Abajo Izquierda',
            'abajo_derecha': 'Abajo Derecha'
        }

        sector_mas_ocupado = max(self.conteo_sectores.items(), key=lambda x: x[1])[0]
        
        return {
            'ocupacion_sectores': {
                'arriba_izquierda': promedio_seguro(self.historial_sectores['arriba_izquierda']),
                'arriba_derecha': promedio_seguro(self.historial_sectores['arriba_derecha']),
                'abajo_izquierda': promedio_seguro(self.historial_sectores['abajo_izquierda']),
                'abajo_derecha': promedio_seguro(self.historial_sectores['abajo_derecha'])
            },
            'sector_mas_ocupado': nombres_sectores[sector_mas_ocupado],
            'ocupacion_promedio': promedio_seguro(self.porcentajes_ocupacion),
            'ocupacion_actual': (self.total_personas / self.capacidad_maxima) * 100,
            'total_personas': self.total_personas,
            'conteo_sectores': self.conteo_sectores,
            'tiempos_personas': getattr(self, 'tiempos_personas', {}),
            'ingresos_salidas': getattr(self, 'ingresos_salidas', {'ingresos': 0, 'salidas': 0})
        }

    def obtener_analisis_tiempo(self):
        """Analiza los tiempos de permanencia y patrones de ocupación"""
        if not self.historial_detecciones:
            return {
                'tiempo_permanencia_promedio': 0,
                'horas_pico': [],
                'patrones_ocupacion': {
                    'manana': 0,
                    'tarde': 0,
                    'noche': 0
                }
            }

        # Calcular tiempo promedio de permanencia
        tiempos_permanencia = []
        permanencia_actual = None
        
        for timestamp, conteo in self.historial_detecciones:
            if conteo > 0 and permanencia_actual is None:
                permanencia_actual = timestamp
            elif conteo == 0 and permanencia_actual is not None:
                tiempo_permanencia = (timestamp - permanencia_actual).total_seconds()
                if tiempo_permanencia > 0:
                    tiempos_permanencia.append(tiempo_permanencia)
                permanencia_actual = None

        # Si hay personas actualmente, incluir el tiempo hasta ahora
        if permanencia_actual is not None:
            tiempos_permanencia.append((datetime.now() - permanencia_actual).total_seconds())

        # Analizar horas pico
        conteo_horas = {}
        for timestamp, conteo in self.historial_detecciones:
            hora = timestamp.hour
            if hora not in conteo_horas:
                conteo_horas[hora] = []
            conteo_horas[hora].append(conteo)

        horas_pico = []
        for hora, conteos in conteo_horas.items():
            promedio_conteo = np.mean(conteos)
            if not np.isnan(promedio_conteo) and promedio_conteo > self.capacidad_maxima * 0.7:  # Más del 70% de ocupación
                horas_pico.append(hora)

        # Función auxiliar para calcular el promedio de ocupación por período
        def obtener_promedio_periodo(hora_inicio, hora_fin):
            conteos = [conteo for _, conteo in self.historial_detecciones if hora_inicio <= _.hour < hora_fin]
            if not conteos:
                return 0
            promedio = np.mean(conteos)
            return 0 if np.isnan(promedio) else promedio

        return {
            'tiempo_permanencia_promedio': np.mean(tiempos_permanencia) if tiempos_permanencia else 0,
            'horas_pico': sorted(horas_pico),
            'patrones_ocupacion': {
                'manana': obtener_promedio_periodo(6, 12),
                'tarde': obtener_promedio_periodo(12, 18),
                'noche': obtener_promedio_periodo(18, 24)
            }
        }

    def reset(self):
        """Reinicia todas las estadísticas y conteos a su estado inicial."""
        self.conteo_sectores = {
            'arriba_izquierda': 0,
            'arriba_derecha': 0,
            'abajo_izquierda': 0,
            'abajo_derecha': 0
        }
        self.total_frames = 0
        self.total_personas = 0
        self.porcentajes_ocupacion = []
        self.historial_sectores = {
            'arriba_izquierda': [],
            'arriba_derecha': [],
            'abajo_izquierda': [],
            'abajo_derecha': []
        }
        self.ultima_actualizacion = datetime.now()
        self.historial_detecciones = []
        if hasattr(self, 'tiempos_personas'):
            self.tiempos_personas = {}
        if hasattr(self, 'ingresos_salidas'):
            self.ingresos_salidas = {'ingresos': 0, 'salidas': 0}

# Instancia global de estadísticas
estadisticas = Estadisticas() 