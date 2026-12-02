"""Métricas locales de Windows para el panel de EVA."""

from collections import defaultdict, deque
from ipaddress import ip_address
import math
import re
import socket
import time

import psutil

try:
    import win32pdh
except ImportError:
    win32pdh = None


class MonitorGPU:
    def __init__(self):
        self.consulta = None
        self.contador = None
        self.reintentar = 0

    def leer(self):
        if win32pdh is None:
            return None
        try:
            if self.consulta is None:
                if time.monotonic() < self.reintentar:
                    return None
                self.consulta = win32pdh.OpenQuery()
                self.contador = win32pdh.AddEnglishCounter(
                    self.consulta, r"\GPU Engine(*)\Utilization Percentage"
                )
                win32pdh.CollectQueryData(self.consulta)
                return None

            win32pdh.CollectQueryData(self.consulta)
            muestras = win32pdh.GetFormattedCounterArray(self.contador, win32pdh.PDH_FMT_DOUBLE)
        except win32pdh.error:
            self.cerrar()
            self.reintentar = time.monotonic() + 30
            return None

        # Cada muestra pertenece a un proceso. Sumarlas por motor físico
        # permite mostrar el motor más ocupado entre todos los adaptadores.
        motores = defaultdict(float)
        for nombre, valor in muestras.items():
            motor = re.match(r"pid_\d+_(luid_.+?_phys_\d+_eng_\d+)_", nombre)
            if motor and math.isfinite(valor) and valor >= 0:
                motores[motor[1]] += valor
        return min(100.0, max(motores.values())) if motores else None

    def cerrar(self):
        if self.consulta is not None:
            try:
                win32pdh.CloseQuery(self.consulta)
            except win32pdh.error:
                pass
            self.consulta = self.contador = None


def _tiene_ip_local(direcciones):
    for direccion in direcciones:
        if direccion.family in (socket.AF_INET, socket.AF_INET6):
            try:
                ip = ip_address(direccion.address.split("%", 1)[0])
                if not ip.is_loopback and not ip.is_unspecified:
                    return True
            except ValueError:
                continue
    return False


class MonitorEquipo:
    def __init__(self):
        self.gpu = MonitorGPU()
        self._primera_cpu = True
        self._red_anterior = {}
        self._hora_red = None
        self._historial_red = deque(maxlen=19)
        self._historial_procesos = deque(maxlen=19)

    def _leer_red(self):
        direcciones = psutil.net_if_addrs()
        activas = {
            nombre for nombre, estado in psutil.net_if_stats().items()
            if estado.isup and _tiene_ip_local(direcciones.get(nombre, ()))
        }
        interfaces = psutil.net_io_counters(pernic=True, nowrap=False)
        actuales = {nombre: interfaces[nombre] for nombre in activas if nombre in interfaces}
        ahora = time.monotonic()
        anteriores, self._red_anterior = self._red_anterior, actuales
        anterior, self._hora_red = self._hora_red, ahora
        if not activas:
            return False, 0.0, 0.0
        compartidas = actuales.keys() & anteriores.keys()
        if anterior is None or ahora <= anterior or not compartidas:
            return True, None, None
        descarga = sum(max(0, actuales[n].bytes_recv - anteriores[n].bytes_recv) for n in compartidas)
        subida = sum(max(0, actuales[n].bytes_sent - anteriores[n].bytes_sent) for n in compartidas)
        factor = 8 / ((ahora - anterior) * 1_000_000)
        return True, descarga * factor, subida * factor

    def leer(self):
        datos = {}
        try:
            cpu = psutil.cpu_percent()
            if not self._primera_cpu:
                datos["cpu"] = cpu
            self._primera_cpu = False
        except (OSError, RuntimeError, psutil.Error):
            self._primera_cpu = True

        try:
            datos["ram"] = psutil.virtual_memory().percent
        except (OSError, RuntimeError, psutil.Error):
            pass
        datos["gpu"] = self.gpu.leer()

        try:
            activa, descarga, subida = self._leer_red()
            datos.update(redActiva=activa, descarga=descarga, subida=subida)
            if descarga is not None and subida is not None:
                self._historial_red.append(descarga + subida)
        except (OSError, RuntimeError, psutil.Error):
            self._red_anterior = {}
            self._hora_red = None

        try:
            datos["procesos"] = len(psutil.pids())
            self._historial_procesos.append(datos["procesos"])
        except (OSError, RuntimeError, psutil.Error):
            pass
        datos["historialRed"] = list(self._historial_red)
        datos["historialProcesos"] = list(self._historial_procesos)
        return datos

    def cerrar(self):
        self.gpu.cerrar()
