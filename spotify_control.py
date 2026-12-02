import errno
import os
import re
import time
import threading
import logging
from functools import wraps

SCOPES = "user-read-playback-state user-modify-playback-state"
spotify = None
estado_spotify = "no_configurado"
motivo_spotify = "sin_inicializar"
_bloqueo = threading.RLock()
MENSAJE_NO_DISPONIBLE = "Spotify no está configurado en este equipo."


class _ErrorConexion(Exception):
    """Fallo del flujo local con mensaje apto para la interfaz."""


def spotify_disponible():
    return estado_spotify == "conectado" and spotify is not None


def _fallo(mensaje=MENSAJE_NO_DISPONIBLE):
    return {"exito": False, "mensaje": mensaje}


def _registrar_error(error):
    global estado_spotify, motivo_spotify
    codigo = getattr(error, "http_status", None)
    # Un error operativo no desactiva toda la integración.
    if codigo == 403:
        return _fallo("Spotify denegó el control. Comprueba que la cuenta conectada tenga Premium y que el dispositivo permita control remoto.")
    if codigo == 404:
        return _fallo("Spotify no encontró el reproductor. Abre Spotify con la misma cuenta y vuelve a intentarlo.")
    if codigo == 429:
        return _fallo("Spotify alcanzó su límite de solicitudes. Espera un momento y vuelve a intentarlo.")
    if codigo == 400:
        return _fallo("Spotify rechazó esta orden. Comprueba que la canción esté disponible y que el reproductor siga abierto.")
    sesion_rechazada = (codigo == 401 or
                       getattr(error, "error", None) in ("invalid_grant", "invalid_client"))
    _estado("error", "La sesión fue rechazada. Conecta de nuevo." if sesion_rechazada else "Spotify no está disponible temporalmente.")
    motivo_spotify = "sesion_rechazada" if sesion_rechazada else "servicio_no_disponible"
    return _fallo()


# Cada cambio invalida resultados pendientes de operaciones anteriores.
_configuracion = None
_revision = 0
_conexion_activa = False
_mensaje = "Spotify no configurado."


def consultar_estado():
    # Consulta sin espera: una operación de reproducción puede tener el lock.
    configuracion = _configuracion
    return {"estado": estado_spotify, "mensaje": _mensaje,
            "disponible": spotify_disponible(),
            "configuracion": dict(configuracion) if configuracion else None,
            "ocupado": _conexion_activa}


def _estado(estado, mensaje):
    global estado_spotify, _mensaje
    estado_spotify = estado
    _mensaje = mensaje


def guardar_configuracion(client_id, redirect_uri):
    global _configuracion, _revision, spotify
    from spotify_config import guardar
    with _bloqueo:
        try:
            nueva = guardar(client_id, redirect_uri)
            if nueva != _configuracion:
                _revision += 1
                spotify = None
            _configuracion = nueva
            if not spotify_disponible():
                _estado("configurado", "Configurado · pendiente de conectar")
            return {"exito": True}
        except ValueError as error:
            return _fallo(str(error))


def _autenticacion(configuracion, cache):
    # Nunca permitir que Spotipy solicite autorización desde un comando.
    for nombre in ("spotipy", "spotipy.client", "spotipy.oauth2", "spotipy.cache_handler"):
        logging.getLogger(nombre).disabled = True
    from spotipy.oauth2 import SpotifyPKCE

    class SesionExistente(SpotifyPKCE):
        def get_access_token(self, code=None, check_cache=True):
            if code is not None:
                return super().get_access_token(code=code, check_cache=False)
            token = self.validate_token(self.cache_handler.get_cached_token())
            if not token or not token.get("access_token"):
                raise ValueError("Sesión no disponible")
            return token["access_token"]

    return SesionExistente(**configuracion, scope=SCOPES, open_browser=False,
                          cache_handler=cache, requests_timeout=5)


def _cliente(auth):
    import spotipy
    cliente = spotipy.Spotify(auth_manager=auth, requests_timeout=5,
                              retries=0, status_retries=0)
    cliente.devices()
    return cliente


def inicializar_spotify():
    """Restaura una sesión sin navegador, sin bloquear el hilo gráfico."""
    global _configuracion, spotify
    from spotify_config import cargar, carpeta_local
    with _bloqueo:
        revision = _revision
    try:
        try:
            configuracion = cargar()
        except ValueError as error:
            with _bloqueo:
                if revision == _revision:
                    _estado("error", str(error))
            return
        with _bloqueo:
            if revision != _revision:
                return
            _configuracion = configuracion
            if not configuracion:
                _estado("no_configurado", "Spotify no configurado.")
                return
            _estado("configurado", "Configurado · pendiente de conectar")
        for nombre in ("spotipy", "spotipy.client", "spotipy.oauth2", "spotipy.cache_handler"):
            logging.getLogger(nombre).disabled = True
        from spotify_sesion import SesionProtegida
        from spotipy.cache_handler import MemoryCacheHandler, CacheFileHandler
        # Trabajar en memoria hasta comprobar que el resultado sigue vigente.
        persistencia = SesionProtegida(configuracion)
        token = persistencia.get_cached_token()
        if (not token and not (carpeta_local() / "spotify_sesion_local").exists()
                and not (carpeta_local() / "spotify.json").exists()):
            token = CacheFileHandler().get_cached_token()  # Solo lectura heredada.
        if not token:
            return
        cache = MemoryCacheHandler(token)
        auth = _autenticacion(configuracion, cache)
        cliente = _cliente(auth)
        with _bloqueo:
            if revision == _revision:
                # Las sesiones heredadas se conservan solo en memoria.
                if persistencia.ruta.exists():
                    persistencia.save_token_to_cache(cache.get_cached_token())
                    auth.cache_handler = persistencia
                spotify = cliente
                _estado("conectado", "Conectado")
    except Exception:
        with _bloqueo:
            if revision == _revision:
                _estado("error", "No se pudo recuperar Spotify. Revisa la configuración o conecta de nuevo.")


def conectar_spotify(*, cancelar=None):
    """Única entrada de autorización interactiva; llamar desde un trabajador."""
    global _conexion_activa, _revision, spotify
    with _bloqueo:
        if _conexion_activa:
            return _fallo("Ya hay una conexión en curso.")
        if not _configuracion:
            return _fallo("Guarda primero la configuración de Spotify.")
        _conexion_activa = True
        _revision += 1
        revision = _revision
        configuracion = dict(_configuracion)
        spotify = None
        _estado("conectando", "Autoriza Spotify en el navegador. Espera máxima: 120 segundos.")
    try:
        import secrets
        import webbrowser
        from http.server import HTTPServer, BaseHTTPRequestHandler
        from urllib.parse import urlsplit, parse_qs
        from spotipy.cache_handler import MemoryCacheHandler
        from spotify_sesion import SesionProtegida
        from spotify_config import carpeta_local, escribir_atomico
        state = secrets.token_urlsafe(32)
        resultado = {}
        uri = urlsplit(configuracion["redirect_uri"])

        class Callback(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                recibido = urlsplit(self.path)
                parametros = parse_qs(recibido.query)
                valido = (recibido.path == uri.path and
                          secrets.compare_digest(parametros.get("state", [""])[0], state))
                if valido:
                    resultado.update(parametros)
                self.send_response(200 if valido else 400)
                self.end_headers()
                self.wfile.write(b"Puedes volver a EVA." if valido else b"Callback no valido.")

        class ServidorCallback(HTTPServer):
            def get_request(self):
                conexion, direccion = super().get_request()
                conexion.settimeout(2)
                return conexion, direccion

            def handle_error(self, request, client_address):
                # No registrar URLs de callback ni detalles de solicitudes.
                pass

        cache = MemoryCacheHandler()
        auth = _autenticacion(configuracion, cache)
        with ServidorCallback(("127.0.0.1", uri.port), Callback) as servidor:
            servidor.timeout = 0.5
            if not webbrowser.open(auth.get_authorize_url(state=state)):
                raise _ErrorConexion("No se pudo abrir el navegador predeterminado de Windows.")
            limite = time.monotonic() + 120
            while not resultado and time.monotonic() < limite:
                if cancelar is not None and cancelar.is_set():
                    return _fallo("La conexión fue cancelada.")
                with _bloqueo:
                    if revision != _revision:
                        return _fallo("La conexión fue cancelada por un cambio de configuración.")
                servidor.handle_request()
        if "error" in resultado:
            raise _ErrorConexion("La autorización se rechazó o canceló en Spotify. Pulsa Guardar y conectar para volver a intentarlo.")
        codigo = resultado.get("code", [None])[0]
        if not codigo:
            raise _ErrorConexion("Spotify no devolvió la autorización. Usa la dirección de retorno exacta del panel y autoriza en el navegador dentro de 2 minutos.")
        auth.get_access_token(code=codigo, check_cache=False)
        cliente = _cliente(auth)
        with _bloqueo:
            if revision != _revision or (cancelar is not None and cancelar.is_set()):
                return _fallo("La configuración cambió; conecta de nuevo.")
            persistencia = SesionProtegida(configuracion)
            persistencia.save_token_to_cache(cache.get_cached_token())
            escribir_atomico(carpeta_local() / "spotify_sesion_local", b"1")
            auth.cache_handler = persistencia
            spotify = cliente
            _estado("conectado", "Conectado")
        return {"exito": True}
    except Exception as error:
        http = getattr(error, 'http_status', None)
        oauth = getattr(error, 'error', None)
        if isinstance(error, _ErrorConexion):
            mensaje = str(error)
        elif isinstance(error, OSError) and (error.errno == errno.EADDRINUSE or getattr(error, 'winerror', None) == 10048):
            mensaje = "El puerto de la dirección de retorno está ocupado. Cierra otra conexión de EVA o registra y usa un puerto distinto."
        elif http == 403:
            mensaje = "Spotify denegó el acceso. Verifica que tu cuenta esté autorizada en la app de Spotify y que su titular tenga Premium."
        elif oauth == 'invalid_client':
            mensaje = "Spotify rechazó el Client ID. Copia el Client ID de tu app desde el panel de Spotify."
        elif http == 401 or oauth == 'invalid_grant':
            mensaje = "Spotify rechazó la autorización. Comprueba la dirección de retorno y vuelve a autorizar en el navegador."
        elif http == 429:
            mensaje = "Spotify alcanzó su límite de solicitudes. Espera antes de volver a conectar."
        else:
            mensaje = "No se pudo conectar con Spotify. Revisa internet e inténtalo de nuevo."
        with _bloqueo:
            if revision == _revision:
                _estado("error", mensaje)
        return _fallo(mensaje)
    finally:
        with _bloqueo:
            _conexion_activa = False


def desconectar_spotify():
    global spotify, _revision
    with _bloqueo:
        _revision += 1
        spotify = None
        try:
            from spotify_sesion import borrar
            borrar()
            _estado("configurado" if _configuracion else "no_configurado",
                    "Configurado · pendiente de conectar" if _configuracion else "Spotify no configurado.")
            return {"exito": True}
        except Exception:
            _estado("error", "Sesión desactivada, pero no se pudo borrar del disco. Intenta desconectar otra vez.")
            return _fallo("No se pudo eliminar la sesión local.")


def _operacion_segura(funcion=None, *, consulta=False):
    """Las consultas auxiliares conservan None; los comandos usan resultados."""
    def decorar(operacion):
        @wraps(operacion)
        def ejecutar(*args, **kwargs):
            if not spotify_disponible():
                return None if consulta else _fallo()
            with _bloqueo:
                if not spotify_disponible():
                    return None if consulta else _fallo()
                try:
                    resultado = operacion(*args, **kwargs)
                    return resultado if consulta or resultado is not None else {"exito": True}
                except Exception as error:
                    resultado = _registrar_error(error)
                    return None if consulta else resultado
        return ejecutar
    return decorar(funcion) if funcion is not None else decorar


def _buscar_pistas(consulta):
    resultado = spotify.search(
        q=consulta,
        type="track",
        limit=10
    )
    return [pista for pista in resultado["tracks"]["items"]
            if pista and pista.get("uri") and pista.get("is_playable", True)]


def _buscar_canciones_del_artista(nombre):
    from comandos_voz import normalizar_intencion

    # Spotify indexa a Anuel con su nombre artístico completo.
    if normalizar_intencion(nombre) == "anuel":
        nombre = "Anuel AA"
    buscado = normalizar_intencion(nombre) or nombre.casefold()
    consulta = 'artist:"' + nombre.replace('"', '') + '"'
    return [pista for pista in _buscar_pistas(consulta) if any(
        (normalizar_intencion(credito["name"]) or credito["name"].casefold()) == buscado
        for credito in pista["artists"]
    )]


def _buscar_cancion(nombre):
    canciones = _buscar_pistas(nombre)
    if not canciones:
        return None

    busqueda = nombre.lower().strip()

    # Quitar expresiones como "de Linkin Park"
    if " de " in busqueda:
        titulo_buscado, artista_buscado = (
            busqueda.split(" de ", 1)
        )
    else:
        titulo_buscado = busqueda
        artista_buscado = ""

    titulo_buscado = titulo_buscado.strip()
    artista_buscado = artista_buscado.strip()

    mejor_cancion = None
    mejor_puntuacion = -1

    for cancion in canciones:

        titulo = cancion["name"].lower().strip()

        artistas = " ".join(
            artista["name"].lower()
            for artista in cancion["artists"]
        )

        puntuacion = 0

        # Título exactamente igual
        if titulo == titulo_buscado:
            puntuacion += 100

        # Título contiene lo buscado
        elif titulo_buscado in titulo:
            puntuacion += 30

        # Artista solicitado
        if (
            artista_buscado
            and artista_buscado in artistas
        ):
            puntuacion += 50

        if puntuacion > mejor_puntuacion:
            mejor_puntuacion = puntuacion
            mejor_cancion = cancion

    return mejor_cancion


@_operacion_segura(consulta=True)
def buscar_cancion(nombre):
    return _buscar_cancion(nombre)


@_operacion_segura(consulta=True)
def obtener_cancion(nombre):
    cancion = _buscar_cancion(nombre)
    if not cancion:
        return None
    return {"titulo": cancion["name"], "artista": cancion["artists"][0]["name"],
            "uri": cancion["uri"]}


def _obtener_dispositivo():
    dispositivos = spotify.devices()["devices"]
    compatibles = [d for d in dispositivos if d.get("id") and not d.get("is_restricted", False)]
    equipo = os.environ.get("COMPUTERNAME", "").casefold()
    for dispositivo in compatibles:
        if equipo and (dispositivo.get("name") or "").casefold() == equipo:
            return dispositivo
    for dispositivo in compatibles:
        if dispositivo.get("is_active"):
            return dispositivo
    for dispositivo in compatibles:
        if dispositivo.get("type", "").lower() == "computer":
            return dispositivo
    return compatibles[0] if compatibles else None


@_operacion_segura(consulta=True)
def obtener_dispositivo():
    return _obtener_dispositivo()


def _informacion_actual(estado):
    cancion = estado["item"]
    dispositivo = estado.get("device") or {}
    return {"exito": True, "titulo": cancion["name"],
            "artista": ", ".join(a["name"] for a in cancion["artists"]),
            "reproduciendo": bool(estado.get("is_playing")),
            "uri": (cancion.get("linked_from") or {}).get("uri") or cancion.get("uri"),
            "dispositivo": dispositivo.get("name") or "",
            "volumen": dispositivo.get("volume_percent")}


def _esperar_reproduccion(condicion, dispositivo_id=None):
    # El reproductor web puede aplicar una orden varios segundos después.
    for espera in (0.5, 1, 2, 3, 4, 5):
        time.sleep(espera)
        estado = spotify.current_playback() or {}
        actual = estado.get("item") or {}
        destino = (estado.get("device") or {}).get("id")
        if ((not dispositivo_id or not destino or destino == dispositivo_id)
                and estado.get("is_playing") and actual and condicion(actual)):
            return _informacion_actual(estado)
    return None


@_operacion_segura
def reproducir_cancion(nombre, *, artista=False):
    if artista:
        canciones = _buscar_canciones_del_artista(nombre)
    else:
        cancion = _buscar_cancion(nombre)
        canciones = [cancion] if cancion else []
    if not canciones:
        return _fallo("No encontré canciones de ese artista." if artista else "No encontré esa canción.")
    dispositivo = _obtener_dispositivo()
    if dispositivo is None:
        # Abrir Spotify solo prepara el reproductor. La API inicia la canción.
        try:
            os.startfile("spotify:")
        except OSError:
            dispositivo = _obtener_dispositivo()
        else:
            for espera in (0.5, 1, 2, 3):
                time.sleep(espera)
                dispositivo = _obtener_dispositivo()
                if dispositivo is not None:
                    break
    if dispositivo is None:
        return _fallo("Abre Spotify con la misma cuenta, reproduce algo una vez y vuelve a pedirme la canción.")

    # Varias pistas del artista dejan una cola utilizable por el botón Siguiente.
    cola = list(dict.fromkeys(cancion["uri"] for cancion in canciones))
    spotify.start_playback(device_id=dispositivo["id"], uris=cola)
    return _esperar_reproduccion(lambda actual: cola[0] in (
        actual.get("uri"), (actual.get("linked_from") or {}).get("uri"),
    ), dispositivo["id"]) or _fallo("Spotify aceptó la orden de reproducción. El reproductor podría tardar en empezar.")


@_operacion_segura
def pausar_musica():
    spotify.pause_playback()
    return {"exito": True, "reproduciendo": False}


@_operacion_segura
def continuar_musica():
    spotify.start_playback()
    return _esperar_reproduccion(lambda _: True)


@_operacion_segura
def siguiente_cancion():
    previo = ((spotify.current_playback() or {}).get("item") or {}).get("uri")
    spotify.next_track()
    return _esperar_reproduccion(lambda actual: actual.get("uri") != previo)


@_operacion_segura
def cancion_anterior():
    previo = ((spotify.current_playback() or {}).get("item") or {}).get("uri")
    spotify.previous_track()
    return _esperar_reproduccion(lambda actual: actual.get("uri") != previo)


@_operacion_segura
def obtener_cancion_actual():
    estado = spotify.current_playback()
    if not estado:
        return _fallo("No hay ninguna reproducción activa en Spotify.")
    if not estado.get("item"):
        return _fallo("No pude identificar la canción actual.")
    return _informacion_actual(estado)


@_operacion_segura
def cambiar_volumen(volumen):
    volumen = max(0, min(100, volumen))
    spotify.volume(volumen)
    return {"exito": True, "volumen": volumen}
