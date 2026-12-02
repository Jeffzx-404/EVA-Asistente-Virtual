"""Validación determinista del enrutador tradicional; no carga modelos ni ejecuta.

Reutiliza únicamente funciones puras del análisis contextual y de parámetros.
El seguimiento mantiene una sola aclaración en memoria durante dos minutos.
"""
from copy import deepcopy
from datetime import datetime
import re
import threading
import time

from comandos_voz import preparar_comando, normalizar_intencion
from eva_inteligencia.contexto import INICIO_ORDEN, analizar_contexto, validar_contexto
from ordenes_compuestas import detectar_compuesta, titulo_literal
from eva_inteligencia.parametros import extraer_parametros, validar_accion
from tiempo_eva import interpretar_momento_alarma, normalizar_manana


VERBO_MUSICAL = r'(?:reproduce|reproducir|ponme|pon|quiero escuchar|quiero o[ií]r|escuchar)'
ARTISTA_MUSICAL = (r'(?:la\s+)?(?:m[uú]sica|canciones|una\s+canci[oó]n(?:\s+cualquiera)?)'
                   r'\s+(?:(?:de|en)\s+spotify\s+)?de\s+')
CONTINUACION_MUSICAL = re.compile(
    r'(?:si )?(?:su musica )?(?:reproducelo|reproducela|reprudcelo|reprudcela|ponlo|ponla)'
    r'(?: (?:aqui|ahora|en spotify))*(?: no (?:lo )?escucho)?|no (?:lo )?escucho'
)
ELECCION_MUSICAL = re.compile(
    r'(?:(?:reproduce|pon|ponme|quiero escuchar) )?'
    r'(?:spotify|cualquiera|(?:una )?cancion cualquiera|cualquier cancion)'
    r'(?: (?:aqui|ahora|en spotify))*'
)
PETICION_RECORDATORIO = re.compile(
    r'^(?:(?:por favor|ahora)[\s,]+)*(?:rec(?:u[eé]rdame|[oó]rdame|uerda\s+me)|av[ií]same|'
    r'(?:(?:crea|crear|pon|poner|programa|programar|guarda|guardar|agrega|agregar|a[nñ]ade|a[nñ]adir)\s+)?'
    r'(?:un\s+)?recordatorio|(?:crea|crear|guarda|guardar|haz|pon)\s+(?:una\s+)?nota'
    r'(?=.*\b(?:hoy|ma[nñ](?:ana|anq|na)|m[nñ]ana|a las?|dentro de|en \d+)\b)|'
    r'(?:necesito|quiero) que me (?:avises|recuerdes))\b[\s,;:]*'
)
_FECHA_RELATIVA = r'(?<!de la )\b(?:pasado ma[nñ]ana|ma[nñ]ana|hoy)\b'
PETICION_ALARMA = re.compile(
    r'^(?:por favor )?(?:(?:pon|ponme|poner|crea|crear|programa|programar|configura|configurar) (?:una )?alarma|'
    r'alarma|despiertame)\b'
)


def _quitar_indicaciones_musicales(texto):
    return re.sub(r'(?:[\s,]+(?:en spotify|aqu[ií]|por favor))+$', '', texto).strip()


def pedido_musical(texto):
    """Extrae el objeto de una petición musical con el verbo delante o detrás."""
    texto = _quitar_indicaciones_musicales(texto)
    inicio = re.match(r'^(?:por favor[,\s]+)?' + VERBO_MUSICAL + r'(?:\s+|$)', texto)
    if inicio:
        return texto[inicio.end():].strip()
    al_final = re.fullmatch(r'(?:por favor[,\s]+)?(' + ARTISTA_MUSICAL + r'.+?)[\s,]+'
                           + VERBO_MUSICAL + r'(?: ahora)?', texto)
    if al_final and not re.search(r'\b(?:no|nunca|jam[aá]s)$', al_final[1]):
        return _quitar_indicaciones_musicales(al_final[1])
    return None


def artista_musical(pedido):
    artista = re.fullmatch(ARTISTA_MUSICAL + r'(.+)', pedido)
    if artista:
        return re.sub(r'[\s,]+ahora$', '', _quitar_indicaciones_musicales(artista[1]))
    return None


def es_consulta_personal(texto):
    t = normalizar_intencion(texto)
    if not re.match(r'^(?:dime |dame )?(?:que (?:fecha|hora|dia)|cual es (?:la |el |mi |tu |su )?(?:fecha|hora|dia)|'
                    r'(?:la )?fecha de|a que hora|cuando (?:es|sera|tengo|empieza|comienza))\b', t):
        return False
    if not re.search(r'\b(?:mi|mis|tu|tus|su|sus|examen|cita|reunion|cumpleanos|entrevista|evento)\b', t):
        return False
    intencion = 'consultar_hora' if re.search(r'\b(?:hora|reloj)\b', t) else 'consultar_fecha'
    return validar_contexto(texto, intencion) is not None


def preparar_recordatorio(texto, ahora):
    """Validar la solicitud local y conservar los datos de una petición incompleta."""
    texto = preparar_comando(texto)
    prefijo = PETICION_RECORDATORIO.match(texto)
    cuerpo = ''
    if prefijo:
        cuerpo = normalizar_manana(texto[prefijo.end():])
        cuerpo = re.sub(r'(?:\s*\{\s*\})+$', '', cuerpo).rstrip(' .,;:')
        cuerpo = re.sub(r'^(?P<fecha>(?:(?:para\s+)?(?:hoy|mañana|pasado mañana)[\s,]+)?)'
                       r'que diga(?: que)?(?:\s+|$)', r'\g<fecha>', cuerpo)
        if not cuerpo.strip():
            return {'estado': 'aclaracion', 'pregunta': '¿Qué quieres que te recuerde?',
                    'pendiente': {'tipo': 'asunto_recordatorio'}}
        texto = 'recuérdame ' + cuerpo
    texto = re.sub(r'\b([ap])\.\s*m\b\.?', r'\1m', texto)
    resultado = extraer_parametros('crear_recordatorio', texto, ahora)
    if resultado['estado'] == 'propuesta':
        return resultado
    alternativas = {}
    for periodo, sufijo in (('am', ' de la mañana'), ('pm', ' de la tarde')):
        alternativa = extraer_parametros('crear_recordatorio', texto + sufijo, ahora)
        if alternativa['estado'] == 'propuesta':
            alternativas[periodo] = alternativa['parametros']
    if alternativas:
        resultado['pendiente'] = {'tipo': 'periodo', 'alternativas': alternativas}
        resultado['pregunta'] = '¿De la mañana o de la tarde?'
    elif (prefijo and cuerpo and not re.search(r'\b(?:a las?|en|dentro de)\s+(?:\d|media hora|una hora)', cuerpo)
          and resultado['pregunta'].startswith(('Indica una sola fecha completa', 'Indica una hora exacta'))):
        resultado['pendiente'] = {'tipo': 'hora_recordatorio', 'texto': texto}
        resultado['pregunta'] = ('¿A qué hora quieres el recordatorio?' if resultado['pregunta'].startswith('Indica una hora exacta')
                                  else '¿Qué día y a qué hora quieres el recordatorio?')
    return resultado


def _completar_hora_recordatorio(texto, respuesta, ahora):
    respuesta = re.sub(r'^(?:la )?hora(?: es)?[\s,:]+', '', normalizar_manana(respuesta))
    if re.match(r'^\d{1,2}:\d{2}\b', respuesta):
        respuesta = 'a las ' + respuesta
    if not re.match(r'^(?:(?:para )?(?:hoy|(?:pasado )?ma[nñ]ana)\s+)?(?:a las?|en|dentro de)\s+', respuesta):
        return None
    revision = preparar_alarma('alarma ' + respuesta, ahora)
    if 'momento' not in revision and 'pendiente' not in revision:
        return revision
    fecha_original = re.search(_FECHA_RELATIVA, texto)
    fecha_respuesta = re.search(_FECHA_RELATIVA, respuesta)
    if fecha_original and fecha_respuesta and fecha_original[0] == fecha_respuesta[0]:
        inicio, fin = fecha_respuesta.span()
        respuesta = (respuesta[:inicio] + ' ' + respuesta[fin:]).strip()
    return preparar_recordatorio(texto + ' ' + respuesta, ahora)


def preparar_alarma(texto, ahora):
    try:
        return {'momento': interpretar_momento_alarma(texto, ahora)}
    except (ValueError, OverflowError, OSError) as error:
        pregunta = str(error)
    alternativas = {}
    for periodo, sufijo in (('am', ' de la mañana'), ('pm', ' de la tarde')):
        try:
            alternativas[periodo] = interpretar_momento_alarma(texto + sufijo, ahora)
        except (ValueError, OverflowError, OSError):
            continue
    if alternativas:
        return {'pregunta': '¿De la mañana o de la tarde?',
                'pendiente': {'tipo': 'periodo_alarma', 'alternativas': alternativas}}
    return {'pregunta': pregunta}


def aclaracion_musical(texto):
    """No convertir una referencia al historial en un nombre de canción."""
    texto = preparar_comando(texto)
    canonico = re.sub(r'^(?:reproduce|reproducir|ponme|pon|quiero escuchar|quiero o[ií]r|escuchar)\s+',
                      'reproduce ', texto)
    # Un título explícito puede llamarse «Igual que ayer» o «Lo de siempre».
    if re.match(r'^reproduce (?:la )?canci[oó]n\s+\S', canonico):
        return None
    contexto = analizar_contexto(canonico)
    if ((contexto and contexto['tipo'] in ('historial_musical_ausente', 'referencia_sin_resolver'))
            or normalizar_intencion(canonico) in ('reproduce musica', 'reproduce la musica',
                'reproduce mi musica', 'reproduce una cancion', 'reproduce algo',
                'reproduce una cancion cualquiera', 'reproduce cualquier cancion')):
        return '¿Qué artista o canción quieres escuchar?'
    return None


class SeguimientoAclaraciones:
    """Consume la respuesta una vez; un comando nuevo invalida lo pendiente.

    Un número de turno evita que un análisis antiguo registre una pregunta
    después de que otro hilo ya haya recibido una nueva instrucción.
    Los bloqueos nunca abarcan voz, almacenamiento, Spotify ni llamadas Tk.
    """
    def __init__(self, *, caducidad=120, reloj=time.monotonic):
        self._reloj = reloj
        self._caducidad = caducidad
        self._bloqueo = threading.Lock()
        self._turno = 0
        self._pendiente = None
        self._spotify = None

    def recordar_spotify(self, consulta, artista, turno, uri=None):
        with self._bloqueo:
            if turno == self._turno:
                datos = {"consulta": consulta, "artista": artista, "uri": uri}
                self._spotify = (datos, self._reloj() + self._caducidad)

    def guardar(self, datos, turno, *, vence=None):
        with self._bloqueo:
            if turno != self._turno:
                return False
            limite = self._reloj() + self._caducidad
            self._pendiente = (deepcopy(datos), min(limite, vence) if vence is not None else limite)
            return True

    def descartar(self, turno):
        with self._bloqueo:
            if turno == self._turno:
                self._pendiente = None

    def recibir(self, texto, ahora):
        t = normalizar_intencion(texto)
        with self._bloqueo:
            self._turno += 1
            turno = self._turno
            pendiente, self._pendiente = self._pendiente, None
            spotify, self._spotify = self._spotify, None
        cancelacion = t in ('cancelar', 'cancela', 'cancelar aclaracion', 'cancela la aclaracion', 'olvida eso', 'no')
        periodos = {'de la manana': 'am', 'por la manana': 'am', 'am': 'am',
                    'de la tarde': 'pm', 'por la tarde': 'pm', 'de la noche': 'pm', 'pm': 'pm'}
        original = preparar_comando(texto)
        hora_completa = re.fullmatch(r'(?:a las? )?(\d{1,2}):(\d{2})', original)
        titulo = re.fullmatch(r'(?:la )?canci[oó]n\s+(.+)', original)
        es_respuesta = (re.match(r'^(?:(?:de la|por la) (?:manana|tarde|noche)|am|pm|si)\b', t)
                        or re.match(r'^(?:a las? )?\d{1,2}:', original)
                        or (titulo is not None and (pendiente is not None or t != 'cancion anterior'))
                        or (pendiente and t.startswith('no ')))
        mensaje = lambda contenido: (turno, {'tipo': 'mensaje', 'mensaje': contenido})
        inteligente = pendiente and pendiente[0]['tipo'] == 'recordatorio_inteligente'
        if inteligente:
            # La propuesta se consumió bajo el mismo bloqueo que las aclaraciones
            # tradicionales: dos «sí» no pueden obtener los mismos parámetros.
            from eva_inteligencia.propuestas_recordatorios import responder_propuesta
            respuesta = None if cancelacion else responder_propuesta(pendiente[0], texto, ahora)
            if (respuesta is not None or cancelacion) and self._reloj() >= pendiente[1]:
                return turno, dict(tipo='mensaje', estado='caducado',
                    mensaje='La propuesta caducó. No se guardó nada. Repite la solicitud completa.')
            if cancelacion:
                return turno, dict(tipo='mensaje', estado='cancelado',
                    mensaje='Propuesta cancelada. No se guardó ningún recordatorio.')
            if respuesta is not None:
                siguiente = respuesta.pop('pendiente', None)
                if siguiente is not None and not self.guardar(siguiente, turno, vence=pendiente[1]):
                    return mensaje('Llegó otra instrucción. Repite el recordatorio completo para revisarlo.')
                return turno, respuesta
        if cancelacion:
            return mensaje('Aclaración cancelada. No se realizó ninguna acción pendiente.' if pendiente
                           else 'No hay una aclaración pendiente que cancelar.')
        if pendiente and self._reloj() < pendiente[1]:
            datos = pendiente[0]
            complemento = None
            if datos['tipo'] == 'hora_recordatorio':
                complemento = _completar_hora_recordatorio(datos['texto'], original, ahora)
            elif (datos['tipo'] == 'asunto_recordatorio' and original and '?' not in texto
                  and not PETICION_RECORDATORIO.match(original)
                  and not re.match(r'^(?:' + INICIO_ORDEN + r'|alarma|adios|gracias)\b', t)):
                complemento = preparar_recordatorio('recuérdame ' + original, ahora)
            if complemento:
                if complemento['estado'] == 'propuesta':
                    return turno, {'tipo': 'recordatorio', 'parametros': complemento['parametros']}
                if not self.guardar(complemento.get('pendiente', datos), turno, vence=pendiente[1]):
                    return mensaje('Llegó otra instrucción. Repite qué quieres que te recuerde.')
                return mensaje(complemento['pregunta'])
        if pendiente is None and spotify and self._reloj() < spotify[1]:
            ultimo = spotify[0]
            if CONTINUACION_MUSICAL.fullmatch(t):
                return turno, dict(ultimo, tipo="spotify_seguimiento", revisar_audio="escucho" in t,
                                   conservar_reproduccion="aqui" in t.split())
            if ELECCION_MUSICAL.fullmatch(t):
                return turno, dict(ultimo, tipo="spotify_seguimiento", revisar_audio=False,
                                   conservar_reproduccion=True)
            correccion = re.fullmatch(r"de\s+(.+)", original)
            if correccion and ultimo["artista"]:
                consulta = artista_musical("música de " + correccion[1])
                return turno, {"tipo": "spotify_seguimiento", "consulta": consulta,
                               "artista": True, "uri": None, "revisar_audio": False}
        if pendiente and pendiente[0]['tipo'] == 'musica' and self._reloj() < pendiente[1]:
            artista = artista_musical(original)
            if not artista and original.startswith('de '):
                artista = artista_musical('música ' + original)
            if artista:
                return turno, {"tipo": "spotify_seguimiento", "consulta": artista,
                               "artista": True, "uri": None, "revisar_audio": False}
        if not es_respuesta:
            return turno, None  # Comando independiente; no concatenar texto libre.
        if pendiente is None or self._reloj() >= pendiente[1]:
            return mensaje('No hay una aclaración vigente. Repite la instrucción completa.')
        datos = pendiente[0]
        if datos['tipo'] == 'periodo' and (t in periodos or hora_completa):
            parametros = datos['alternativas'].get(periodos.get(t))
            if hora_completa:
                # Sólo seleccionar una alternativa ya validada; no inventar otra hora.
                parametros = next((p for p in datos['alternativas'].values()
                    if (p['hora'], p['minuto']) == (int(hora_completa[1]), int(hora_completa[2]))), None)
            if parametros is not None:
                parametros = validar_accion('crear_recordatorio', parametros)
                momento = datetime.strptime(parametros['fecha'], '%Y-%m-%d').replace(
                    hour=parametros['hora'], minute=parametros['minuto'])
                if momento > ahora:
                    return turno, {'tipo': 'recordatorio', 'parametros': parametros}
            return mensaje('Esa fecha y hora no son válidas o ya pasaron. Repite el recordatorio completo.')
        if datos['tipo'] == 'periodo_alarma':
            momento = datos['alternativas'].get(periodos.get(t))
            if hora_completa:
                momento = next((m for m in datos['alternativas'].values()
                    if (m.hour, m.minute) == (int(hora_completa[1]), int(hora_completa[2]))), None)
            if momento is not None and momento > ahora:
                return turno, {'tipo': 'alarma', 'momento': momento}
            return mensaje('La hora elegida no es válida o ya pasó. Indica otra hora para la alarma.')
        if datos['tipo'] == 'musica' and titulo:
            consulta = titulo[1].strip()
            if detectar_compuesta('reproduce la canción ' + consulta):
                return mensaje('Indica una sola canción, sin añadir otras instrucciones.')
            consulta = titulo_literal('la canción ' + consulta) or consulta
            try:
                validar_accion('spotify_reproducir', {'accion': 'reproducir_cancion', 'consulta': consulta})
            except ValueError:
                return mensaje('Indica un título válido en una instrucción completa.')
            return turno, {'tipo': 'musica', 'consulta': consulta}
        return mensaje('La respuesta no completa los datos solicitados. Repite la instrucción completa.')
