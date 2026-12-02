"""Fallback de texto opcional. No ejecuta acciones ni conserva conversaciones."""
import threading
import time
import re
from collections import deque

MODELO_GEMINI = "gemini-3.5-flash-lite"
MODELO_RESPALDO = "gemini-3.6-flash"
NO_CONFIGURADO = "Gemini no está configurado en este equipo."
NO_DISPONIBLE = "No pude consultar Gemini en este momento. Inténtalo más tarde."
ALTA_DEMANDA = "Gemini no está disponible temporalmente. Vuelve a probar en unos momentos."
TIEMPO_AGOTADO = "Gemini tardó demasiado en responder. Vuelve a probar en unos momentos."
LIMITE_USO = "Gemini alcanzó un límite de uso. Espera un momento y revisa la cuota de tu proyecto antes de intentarlo otra vez."
OCUPADO = "Estoy procesando otra consulta. Inténtalo nuevamente en unos segundos."
COOLDOWN_SEGUNDOS = 60
EN_COOLDOWN = "Gemini alcanzó temporalmente su límite de uso. Inténtalo nuevamente en unos momentos."
_ultimo_429 = None
_cliente = None
_inicializacion = threading.Lock()
_consulta = threading.Lock()
_clave = ""
_cargado = False
_revision = 0
_historial = deque(maxlen=4)
_estado = "no_configurado"
_mensaje = NO_CONFIGURADO
_origen = ""


def _diagnosticar_429(error, clave_usada=""):
    """Registrar solo campos de cuota; nunca volcar mensajes o cuerpos completos."""
    try:
        datos = getattr(error, "details", {})
        if not isinstance(datos, dict):
            datos = {}
        datos = datos.get("error", datos)
        if not isinstance(datos, dict):
            datos = {}
        # Reconstruir el mensaje evita revelar secretos incluidos en texto libre.
        texto = str(getattr(error, "message", "")).casefold()
        mensaje = "Cuota agotada o limite de solicitudes alcanzado."
        if "per day" in texto or "perday" in texto:
            mensaje = "Limite diario de solicitudes alcanzado."
        elif "per minute" in texto or "perminute" in texto:
            mensaje = "Limite de solicitudes por minuto alcanzado."
        print("Gemini HTTP: 429")
        nombre_tipo = type(error).__name__
        print("Tipo de error:", nombre_tipo if re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]{0,79}", nombre_tipo) else "Error")
        print("Mensaje de cuota:", mensaje)
        detalles = datos.get("details", [])
        if not isinstance(detalles, list):
            detalles = []
        for entrada in detalles:
            if not isinstance(entrada, dict):
                continue
            if entrada.get("@type") == "type.googleapis.com/google.rpc.RetryInfo":
                demora = entrada.get("retryDelay")
                if isinstance(demora, str) and re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]{1,9})?s", demora):
                    print("retry_after:", demora)
            if entrada.get("@type") == "type.googleapis.com/google.rpc.QuotaFailure":
                violaciones = entrada.get("violations", [])
                if not isinstance(violaciones, list):
                    continue
                for violacion in violaciones:
                    if not isinstance(violacion, dict):
                        continue
                    for campo in ("quotaId", "quotaMetric"):
                        valor = violacion.get(campo)
                        if (isinstance(valor, str) and re.fullmatch(r"[A-Za-z0-9_./-]{1,200}", valor)
                                and not any(secreto and secreto in valor for secreto in (clave_usada, _clave))
                                and "AIza" not in valor):
                            print("Cuota/limite:", valor)
        respuesta = getattr(error, "response", None)
        cabeceras = getattr(respuesta, "headers", {})
        demora = cabeceras.get("retry-after") if cabeceras else None
        if isinstance(demora, str) and re.fullmatch(r"[0-9]{1,8}", demora):
            print("retry_after:", demora, "segundos")
    except Exception:
        # El diagnostico nunca debe impedir el cooldown ni mostrar excepciones.
        pass


def consultar_estado_gemini():
    """Instantánea pública sin claves ni operaciones de disco/red."""
    return {"estado": _estado, "mensaje": _mensaje, "origen": _origen,
            "ocupado": _consulta.locked()}


def recargar_gemini():
    global _clave, _cargado, _cliente, _revision, _estado, _mensaje, _origen
    with _inicializacion:
        _revision += 1
        _historial.clear()
        _cliente = None
        _clave = ""
        _cargado = True
        try:
            from gemini_config import cargar
            _clave, _origen = cargar()
            _estado = "configurado" if _clave else "no_configurado"
            _mensaje = ("Configurado desde " + _origen + ". Pendiente de probar."
                        if _clave else NO_CONFIGURADO)
        except Exception:
            _origen = ""
            _estado = "error"
            _mensaje = "No se pudo leer la configuración local de Gemini. Guarda una nueva clave."


def guardar_configuracion_gemini(clave):
    try:
        from gemini_config import guardar
        with _inicializacion:
            guardar(clave)
        recargar_gemini()
        return {"exito": _estado == "configurado", "mensaje": _mensaje}
    except ValueError as error:
        return {"exito": False, "mensaje": str(error)}
    except Exception:
        return {"exito": False, "mensaje": "No se pudo guardar la configuración de Gemini."}


def desconectar_gemini():
    try:
        from gemini_config import borrar
        with _inicializacion:
            borrar()
        recargar_gemini()
        return {"exito": _estado != "error", "mensaje": _mensaje}
    except Exception:
        return {"exito": False, "mensaje": "No se pudo borrar la configuración local de Gemini."}


def inicializar_gemini():
    """Preparar el cliente sin red; la ausencia del SDK nunca impide iniciar EVA."""
    global _cliente, _estado, _mensaje
    if not _cargado:
        recargar_gemini()
    with _inicializacion:
        if _cliente is not None:
            return True
        clave = _clave
        if not clave:
            return False
        try:
            from google import genai
            from google.genai import types
            _cliente = genai.Client(
                api_key=clave, vertexai=False,
                http_options=types.HttpOptions(
                    timeout=15000,
                    retry_options=types.HttpRetryOptions(attempts=1),
                ),
            )
            return True
        except Exception:
            # No registrar excepciones del SDK: pueden contener datos privados.
            _estado, _mensaje = "error", "No se pudo preparar Gemini. Comprueba que google-genai esté instalado."
            return False


def gemini_disponible():
    """Indica preparación local, sin comprobar internet ni consumir cuota."""
    return _cliente is not None


def preguntar_gemini(texto, *, _prueba=False):
    """Devuelve solo texto y admite una consulta activa, sin cola de espera."""
    global _estado, _mensaje, _ultimo_429
    if not _consulta.acquire(blocking=False):
        return OCUPADO
    revision = None
    clave = ""
    try:
        if not isinstance(texto, str) or not texto.strip():
            return "Escribe una pregunta para Gemini."
        if not inicializar_gemini():
            return _mensaje
        with _inicializacion:
            revision = _revision
            cliente, clave = _cliente, _clave
            if (_ultimo_429 is not None and _ultimo_429[0] == revision
                    and time.monotonic() - _ultimo_429[1] < COOLDOWN_SEGUNDOS):
                return EN_COOLDOWN
            if _prueba:
                _estado, _mensaje = "probando", "Probando conexión con Gemini…"
            historial = () if _prueba else tuple(_historial)
        config = {
            "system_instruction": "Esta es una prueba de conexión. Responde únicamente OK." if _prueba else (
                "Responde en español con lenguaje sencillo, claro y natural para un asistente de voz. "
                "Para preguntas generales, ofrece una explicación de aproximadamente 60 a 120 palabras. "
                "Usa menos palabras si la pregunta se responde claramente en pocas frases. "
                "Evita relleno, repeticiones, Markdown innecesario y listas largas, salvo que sean realmente útiles. "
                "Concluye la explicación de forma completa dentro de esa extensión. "
                "EVA puede realizar acciones locales mediante sus propios comandos. "
                "Si la petición parece una orden de EVA y le falta precisión, "
                "pide que indique la acción y su objetivo. No declares que ejecutaste una acción."
            ),
            # 16 tokens agotaban la salida antes de producir texto (MAX_TOKENS).
            "max_output_tokens": 256 if _prueba else 1024,
            "response_mime_type": "text/plain",
        }
        pregunta = texto.strip()
        mensajes = [
            {"role": rol, "parts": [{"text": frase}]}
            for consulta, respuesta_previa in historial
            for rol, frase in (("user", consulta), ("model", respuesta_previa))
        ]
        mensajes.append({"role": "user", "parts": [{"text": pregunta}]})
        try:
            respuesta = cliente.models.generate_content(model=MODELO_GEMINI, contents=mensajes, config=config)
        except Exception as error:
            if str(getattr(error, "code", None)) not in ("404", "503", "504"):
                raise
            with _inicializacion:
                if revision != _revision:
                    return "La configuración de Gemini cambió. Inténtalo nuevamente."
            respuesta = cliente.models.generate_content(model=MODELO_RESPALDO, contents=mensajes, config=config)
        contenido = respuesta.text
        if not isinstance(contenido, str) or not contenido.strip():
            agotado = any(getattr(c.finish_reason, "value", c.finish_reason) == "MAX_TOKENS"
                          for c in (respuesta.candidates or []))
            mensaje = ("Gemini agotó el presupuesto antes de completar la respuesta. Inténtalo con una pregunta más concreta."
                       if agotado else "Gemini no pudo generar una respuesta para esta pregunta.")
            with _inicializacion:
                if revision == _revision:
                    _estado, _mensaje = "error", mensaje
            return mensaje
        contenido = contenido.strip()
        if clave:
            contenido = contenido.replace(clave, "[dato privado]")
        with _inicializacion:
            if revision != _revision:
                return "La configuración de Gemini cambió. Inténtalo nuevamente."
            if not _prueba:
                consulta_segura = pregunta.replace(clave, "[dato privado]") if clave else pregunta
                _historial.append((consulta_segura[:1800], contenido[:1800]))
            _estado, _mensaje = "conectado", "Conexión con Gemini verificada."
        return contenido
    except Exception as error:
        # Usar códigos estructurados. El cuerpo puede incluir información privada.
        codigo = getattr(error, "code", None)
        estado = str(getattr(error, "status", "")).upper()
        if str(codigo) == "429" or estado == "RESOURCE_EXHAUSTED":
            _ultimo_429 = (revision, time.monotonic())
            _diagnosticar_429(error, clave)
            mensaje = LIMITE_USO
        elif str(codigo) == "503" or estado == "UNAVAILABLE":
            mensaje = ALTA_DEMANDA
        elif str(codigo) == "504" or estado == "DEADLINE_EXCEEDED":
            mensaje = TIEMPO_AGOTADO
        elif str(codigo) == "400" or estado == "INVALID_ARGUMENT":
            mensaje = "Google rechazó la solicitud de Gemini. Comprueba que la clave de Google AI Studio sea válida y vuelve a probar."
        elif str(codigo) in ("401", "403") or estado in ("UNAUTHENTICATED", "PERMISSION_DENIED"):
            mensaje = "Gemini rechazó el acceso. Revisa la clave y los permisos de su proyecto en Google AI Studio."
        elif str(codigo) == "404" or estado == "NOT_FOUND":
            mensaje = "El modelo de Gemini no está disponible para este proyecto de Google AI Studio."
        else:
            mensaje = NO_DISPONIBLE
        with _inicializacion:
            if revision == _revision:
                _estado, _mensaje = "error", mensaje
        return mensaje
    finally:
        _consulta.release()


def probar_conexion_gemini():
    """Llamada mínima y explícita; usar desde un trabajador de la interfaz."""
    resultado = preguntar_gemini("Responde únicamente: OK", _prueba=True)
    return {"exito": _estado == "conectado" and resultado != OCUPADO,
            "mensaje": _mensaje if _estado == "conectado" else resultado}
