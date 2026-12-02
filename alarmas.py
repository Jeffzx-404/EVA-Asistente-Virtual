import threading
import winsound
from datetime import datetime, timedelta

from persistencia import AlmacenJSON, ErrorPersistencia, avisar


def _validar_alarmas(datos):
    if not isinstance(datos, list) or any(not isinstance(valor, str) for valor in datos):
        return [], False
    try:
        for valor in datos:
            momento = datetime.fromisoformat(valor)
            if momento.tzinfo is not None or momento.isoformat() != valor:
                return [], False
    except ValueError:
        return [], False
    return datos, True


_almacen = AlmacenJSON("alarmas.json", _validar_alarmas, list)
_cierre = threading.Event()
_sonido = None
_bloqueo = threading.Lock()
_vigilante = None
_FechaHora = datetime
alarma_sonando = False


def obtener_alarmas_pendientes():
    try:
        with _almacen.transaccion() as ruta:
            return sorted(datetime.fromisoformat(valor) for valor in _almacen.leer(ruta))
    except ErrorPersistencia as error:
        avisar(str(error))
        return None


def sonar_alarma(interrumpir):
    global alarma_sonando
    try:
        while not _cierre.is_set() and not interrumpir.is_set():
            try:
                winsound.Beep(1000, 600)
            except RuntimeError:
                winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
            interrumpir.wait(0.35)
    except RuntimeError:
        avisar("Windows no pudo reproducir el sonido de la alarma.")
    finally:
        with _bloqueo:
            if _sonido is interrumpir:
                alarma_sonando = False


def detener_alarma():
    global alarma_sonando
    with _bloqueo:
        if alarma_sonando:
            _sonido.set()
            alarma_sonando = False
            return True
    return False


def _activar_alarma():
    global alarma_sonando, _sonido
    with _bloqueo:
        if _cierre.is_set():
            return False
        if not alarma_sonando:
            _sonido = threading.Event()
            hilo = threading.Thread(target=sonar_alarma, args=(_sonido,), daemon=True)
            hilo.start()
            alarma_sonando = True
        return True


def _revisar_alarmas(funcion_aviso):
    ahora = datetime.now()
    # Leer y retirar en una sola transacción para que sólo una instancia suene.
    with _almacen.transaccion() as ruta:
        datos = _almacen.leer(ruta)
        pendientes = [valor for valor in datos if datetime.fromisoformat(valor) > ahora]
        if len(pendientes) == len(datos) or not _activar_alarma():
            return
        _almacen.guardar(ruta, pendientes)
    try:
        funcion_aviso("La alarma está sonando.")
    except Exception:
        avisar("La alarma se activó, pero no se pudo mostrar su aviso.")


def iniciar_alarmas(funcion_aviso):
    global _vigilante
    with _bloqueo:
        if _cierre.is_set() or _vigilante is not None:
            return

        def vigilar():
            while not _cierre.is_set():
                try:
                    _revisar_alarmas(funcion_aviso)
                except ErrorPersistencia as error:
                    avisar(str(error))
                _cierre.wait(1)

        hilo = threading.Thread(target=vigilar, name="EVA-alarmas", daemon=True)
        hilo.start()
        _vigilante = hilo


def crear_alarma(hora, minuto, funcion_aviso, *, momento=None):
    if _cierre.is_set():
        return False
    if type(hora) is not int or type(minuto) is not int or not (0 <= hora <= 23 and 0 <= minuto <= 59):
        raise ValueError("Hora de alarma inválida.")
    ahora = datetime.now()
    if momento is None:
        # La llamada heredada aún admite la próxima ocurrencia, incluido este minuto.
        vencimiento = ahora.replace(hour=hora, minute=minuto, second=0, microsecond=0)
        if vencimiento < ahora.replace(second=0, microsecond=0):
            vencimiento += timedelta(days=1)
    else:
        if not isinstance(momento, _FechaHora):
            raise ValueError("Indica una fecha y hora completas para la alarma.")
        vencimiento = momento.astimezone().replace(tzinfo=None) if momento.tzinfo else momento
        if (vencimiento.hour, vencimiento.minute) != (hora, minuto) or vencimiento <= ahora:
            raise ValueError("La fecha y hora de la alarma ya pasaron o no coinciden con sus parámetros.")
        if (_FechaHora.fromtimestamp(vencimiento.timestamp()) != vencimiento
                or vencimiento.replace(fold=1).timestamp() != vencimiento.timestamp()):
            raise ValueError("La hora local es ambigua o inexistente por cambio de horario.")

    try:
        with _almacen.transaccion() as ruta:
            pendientes = _almacen.leer(ruta)
            if _cierre.is_set():
                return False
            valor = vencimiento.isoformat()
            if valor not in pendientes:
                _almacen.guardar(ruta, [*pendientes, valor])
    except ErrorPersistencia as error:
        avisar(str(error))
        return False
    iniciar_alarmas(funcion_aviso)
    return True


def cerrar_alarmas():
    _cierre.set()
    detener_alarma()
