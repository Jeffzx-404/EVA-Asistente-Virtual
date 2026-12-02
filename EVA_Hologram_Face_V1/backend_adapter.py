"""Qt adapter for EVA's existing router, without Tk or a second GUI loop.

All backend calls run in one worker. GUI events cross a queued Qt signal.
The injected interface reuses main.py's existing minimal-start hook; main.py
is executed only in that controlled context, never imported conventionally.
"""
import importlib.util
from datetime import datetime
from queue import Queue, Empty, Full
import threading
import time
from PySide6.QtCore import QObject,Property,Signal,Slot,Qt
import alarmas
import gemini_control as gemini
import spotify_control as spotify
from recordatorios import obtener_recordatorios_pendientes
from spotify_config import REDIRECT_PREDETERMINADO
from metricas_equipo import MonitorEquipo


def agenda_snapshot():
    records = obtener_recordatorios_pendientes()
    alarms = alarmas.obtener_alarmas_pendientes()
    entries = sorted(records or (), key=lambda r: (r['fecha'], r['hora'], r['minuto']))
    return {
        'alarms': [{'when': value.strftime('%d/%m/%Y %H:%M')} for value in alarms or ()],
        'alarmsError': alarms is None,
        'ringing': alarmas.alarma_sonando,
        'reminders': [{'text': r['texto'], 'when': (
            f"{datetime.strptime(r['fecha'], '%Y-%m-%d'):%d/%m/%Y} {r['hora']:02d}:{r['minuto']:02d}"
        )} for r in entries],
        'remindersError': records is None,
    }


class BackendInterface:
    solo_estados=True  # Suppress Tk, greetings and automatic startup in main.py.

    def __init__(self,adapter):
        self.adapter=adapter
        self.module=None
        self.jobs=Queue(maxsize=8)
        self.closed=threading.Event()
        self.turn_lock=threading.RLock()
        self.sequence=0
        self.current=0
        self.callbacks=[]
        self.waiters=set()
        self.waiter_lock=threading.Lock()
        self.services=[]

    def emit(self,kind,**values):
        if not self.closed.is_set():self.adapter.event.emit({'kind':kind,'job':self.current,**values})

    def agregar_mensaje(self,persona,texto):
        self.emit('message',speaker=persona,text=str(texto))

    def mostrar_reproductor_spotify(self, result):
        self.emit('player', data=result)

    def iniciar_actividad(self,state):
        # Whisper model-loading notifications are not microphone capture.
        if threading.current_thread() is self.adapter.worker:
            self.emit('phase',phase='ESCUCHANDO' if state=='ESCUCHANDO' else 'PROCESANDO')

    def finalizar_actividad(self,state):
        if threading.current_thread() is self.adapter.worker:self.emit('phase',phase='PROCESANDO')

    def configurar_cierre(self,callback):
        self.callbacks.append(callback)

    def solicitar_cierre(self):
        self.emit('close')

    def mostrar_recordatorio(self,texto):
        # Never acknowledge/removes a reminder merely because it was queued.
        # The chat delivery signal is acknowledged only on the GUI thread.
        delivered=threading.Event()
        self.emit('delivery',text=str(texto),ack=delivered)
        while not self.closed.is_set():
            if delivered.wait(.1):return True
        return False

    def avisar_recordatorio(self,texto):
        if not self.mostrar_recordatorio(texto):
            return False
        self.speak(texto, registrar=False)
        return True

    def avisar_alarma(self,texto):
        self.emit('alarm_notice',text=texto)

    def speak(self,text,*,registrar=True):
        if self.closed.is_set():return
        with self.turn_lock:
            if self.closed.is_set():return
            self.module.medir_primera_respuesta()
            if registrar:self.agregar_mensaje('EVA',text)
            finished=threading.Event()
            with self.waiter_lock:self.waiters.add(finished)
            self.emit('speech',text=str(text),ack=finished)
            try:
                while not self.closed.is_set() and not finished.wait(.1):pass
            finally:
                with self.waiter_lock:self.waiters.discard(finished)

    def iniciar(self):
        m=self.module
        if self.closed.is_set():return
        close_lock=threading.Lock()
        close_state=[False]
        original_close=m.whisper.cerrar
        def close_once():
            with close_lock:
                if close_state[0]:return
                original_close();close_state[0]=True
        m.whisper.cerrar=close_once
        # Restore real components skipped by the minimal import, without the
        # legacy GUI or an automatic greeting. No command logic is copied.
        m.preferencias=m.cargar_preferencias()
        m.observador_inteligencia=m.crear_observador()
        m.fallback_lectura=m.crear_fallback()
        m.fallback_recordatorios=m.crear_fallback_recordatorios()
        self.services=[m.observador_inteligencia,m.fallback_lectura,m.fallback_recordatorios]
        m.configurar_avisos(lambda text:self.agregar_mensaje('EVA',text))
        m.hablar=self.speak  # Replace voice transport only, not router/answers.
        original_listen=m.reconocedor.listen
        def bounded_listen(source,*args,**kwargs):
            kwargs.setdefault('timeout',7)
            kwargs.setdefault('phrase_time_limit',18)
            return original_listen(source,*args,**kwargs)
        m.reconocedor.listen=bounded_listen
        if self.adapter.start_services:
            m.iniciar_alarmas(m.avisar_alarma)
            m.iniciar_recordatorios(m.avisar_recordatorio)
        self.emit('ready')
        try:
            while not self.closed.is_set():
                try:job,kind,value=self.jobs.get(timeout=.1)
                except Empty:continue
                if kind == 'agenda':
                    try:
                        self.emit('agenda', data=agenda_snapshot())
                    except Exception:
                        self.emit('agenda', data={'remindersError': True, 'alarmsError': True})
                    finally:
                        self.jobs.task_done()
                    continue
                if kind == 'player_control':
                    try:
                        commands = {
                            'pause': m.pausar_musica,
                            'resume': m.continuar_musica,
                            'next': m.siguiente_cancion,
                        }
                        result = commands[value]()
                        self.emit('player_done', action=value, data=result)
                    except Exception:
                        self.emit('player_done', action=value, data={
                            'exito': False, 'mensaje': 'No se pudo enviar el control a Spotify.',
                        })
                    finally:
                        self.jobs.task_done()
                    continue
                self.current=job
                try:
                    with self.turn_lock:
                        if self.closed.is_set():break
                        self.emit('phase',phase='PROCESANDO')
                        if kind=='text':m.procesar_desde_interfaz(value)
                        elif kind=='mic':
                            self.ensure_whisper()
                            if not self.closed.is_set():m.escuchar_desde_interfaz()
                except m.sr.WaitTimeoutError:
                    self.agregar_mensaje('EVA','No detecté voz. Puedes volver a pulsar el micrófono o escribir.')
                except m.WhisperNoDisponible:
                    self.agregar_mensaje('EVA','Whisper no está disponible. Puedes seguir escribiendo; revisa la carga del modelo local.')
                except (OSError,AttributeError) as error:
                    # Device/dependency failures never expose paths/credentials.
                    self.agregar_mensaje('EVA','No se pudo usar el micrófono.' if kind=='mic' else 'No se pudo completar la acción solicitada.')
                except Exception:
                    self.agregar_mensaje('EVA','Ocurrió un error al procesar la petición. Puedes intentar otra consulta.')
                finally:
                    self.emit('done');self.jobs.task_done()
        finally:
            m.cerrar_recordatorios();m.cerrar_alarmas()
            for service in self.services:service.cerrar()
            m.whisper.cerrar()

    def ensure_whisper(self):
        whisper=self.module.whisper
        whisper.iniciar()  # Existing idempotent persistent controller.
        deadline=time.monotonic()+90
        while not self.closed.is_set() and whisper.estado=='cargando' and time.monotonic()<deadline:
            self.closed.wait(.1)
        if not self.closed.is_set() and whisper.estado!='listo':
            raise self.module.WhisperNoDisponible('Whisper no disponible')

    def stop(self):
        self.closed.set()
        with self.waiter_lock:
            for waiter in self.waiters:waiter.set()
        # This may wait for native audio/model resources, so it runs outside GUI.
        if self.module is not None and hasattr(self.module,'whisper'):
            self.module.whisper.cerrar()


class BackendAdapter(QObject):
    event=Signal(object)
    changed=Signal()
    message=Signal(str,str)
    closeRequested=Signal()
    stopped=Signal()
    agendaChanged=Signal()
    agendaNotice=Signal(str)
    metricsChanged=Signal()
    servicesChanged=Signal()
    playerChanged=Signal()
    playerNotice=Signal(str)

    def __init__(self,voice,parent=None,*,start_services=True,microphone=True):
        super().__init__(parent)
        self.voice=voice;self.start_services=start_services;self.microphone_enabled=microphone
        self.interface=BackendInterface(self)
        self._ready=False;self._closed=False;self._pending=0;self._phase='PROCESANDO';self._active_job=0
        self._voice_ack=None;self._state='PROCESANDO';self.error=None
        self.worker=threading.Thread(target=self._run,name='EVA-backend-Qt',daemon=True)
        self._agenda = {}
        self._agenda_pending = False
        self._metrics = {}
        self.metrics_worker = threading.Thread(target=self._run_metrics, name='EVA-metrics-Qt', daemon=True)
        self._services = {}
        self._service_action = 'loading'
        self._service_messages = {}
        self._service_jobs = Queue(maxsize=1)
        self.service_worker = threading.Thread(target=self._run_services, name='EVA-services-Qt', daemon=True)
        self._player = {}
        self._player_pending = False
        self.closer=None
        self.event.connect(self._receive,Qt.ConnectionType.QueuedConnection)
        voice.changed.connect(self._update_state)
        voice.playbackFinished.connect(self._voice_finished)
        voice.failed.connect(self._voice_failed)

    ready=Property(bool,lambda self:self._ready and not self._closed,notify=changed)
    busy=Property(bool,lambda self:self._pending>0 or self.voice.busy or not self._ready,notify=changed)
    state=Property(str,lambda self:self._state,notify=changed)
    canListen=Property(bool,lambda self:self.microphone_enabled and self._ready and not self._closed and self._pending==0 and not self.voice.busy,notify=changed)
    agenda = Property('QVariantMap', lambda self: self._agenda, notify=agendaChanged)
    systemMetrics = Property('QVariantMap', lambda self: self._metrics, notify=metricsChanged)
    services = Property('QVariantMap', lambda self: self._services, notify=servicesChanged)
    serviceAction = Property(str, lambda self: self._service_action, notify=servicesChanged)
    spotifyRedirect = Property(str, lambda self: REDIRECT_PREDETERMINADO, constant=True)
    spotifyPlayer = Property('QVariantMap', lambda self: self._player, notify=playerChanged)
    spotifyPlayerBusy = Property(bool, lambda self: self._player_pending, notify=playerChanged)

    def start(self):
        self.service_worker.start()
        self.worker.start()
        self.metrics_worker.start()

    def _run_metrics(self):
        monitor = MonitorEquipo()
        try:
            while not self.interface.closed.is_set():
                self.event.emit({'kind': 'metrics', 'data': monitor.leer()})
                self.interface.closed.wait(2)
        finally:
            monitor.cerrar()

    def _run_services(self):
        notices = {}
        for name, initialize in (('gemini', gemini.recargar_gemini), ('spotify', spotify.inicializar_spotify)):
            try:
                initialize()
            except Exception:
                notices[name] = 'No se pudo cargar la configuración. Intenta conectar el servicio de nuevo.'
        self.event.emit({'kind': 'service', 'action': 'loading', 'notices': notices})
        actions = {
            'spotify_disconnect': spotify.desconectar_spotify,
            'gemini_disconnect': gemini.desconectar_gemini,
            'gemini_test': gemini.probar_conexion_gemini,
        }
        while not self.interface.closed.is_set():
            try:
                action, first, second = self._service_jobs.get(timeout=.1)
            except Empty:
                continue
            try:
                if self.interface.closed.is_set():
                    return
                if action == 'spotify_connect':
                    result = spotify.guardar_configuracion(first, second)
                    if result['exito']:
                        result = spotify.conectar_spotify(cancelar=self.interface.closed)
                elif action == 'gemini_save':
                    result = gemini.guardar_configuracion_gemini(first)
                    if result['exito']:
                        result = gemini.probar_conexion_gemini()
                else:
                    result = actions[action]()
                notice = result.get('mensaje', '') if not result['exito'] else ''
            except Exception:
                notice = 'No se pudo completar la operación. Revisa la configuración e inténtalo otra vez.'
            finally:
                self._service_jobs.task_done()
            self.event.emit({'kind': 'service', 'action': action, 'notice': notice})

    def _refresh_services(self):
        spotify_status = spotify.consultar_estado()
        gemini_status = gemini.consultar_estado_gemini()
        for name, status in (('spotify', spotify_status), ('gemini', gemini_status)):
            status['notice'] = self._service_messages.get(name, '')
        self._services = {'spotify': spotify_status, 'gemini': gemini_status}
        self.servicesChanged.emit()

    @Slot(str, str, str, result=bool)
    def configureService(self, action, first, second):
        if self._closed or self._service_action or action not in (
            'spotify_connect', 'spotify_disconnect', 'gemini_save', 'gemini_test', 'gemini_disconnect',
        ):
            return False
        self._service_action = action
        self._service_messages.pop(action.split('_', 1)[0], None)
        self._service_jobs.put_nowait((action, first, second))
        self._refresh_services()
        return True

    @Slot()
    def refreshAgenda(self):
        if self._agenda_pending or not self.ready:
            return
        try:
            self.interface.jobs.put_nowait((0, 'agenda', None))
        except Full:
            return
        self._agenda_pending = True

    @Slot()
    def stopAlarm(self):
        if self.ready and alarmas.detener_alarma():
            self.refreshAgenda()

    @Slot(str, result=bool)
    def controlSpotify(self, action):
        if (not self.ready or self._player_pending or not self._player
                or action not in ('pause', 'resume', 'next')):
            return False
        try:
            self.interface.jobs.put_nowait((0, 'player_control', action))
        except Full:
            return False
        self._player_pending = True
        self.playerChanged.emit()
        return True

    def _update_player(self, result):
        if result.get('titulo'):
            self._player = {key: result[key] for key in ('titulo', 'artista', 'reproduciendo')}
            self._player['dispositivo'] = result.get('dispositivo', '')
        elif self._player and 'reproduciendo' in result:
            self._player = {**self._player, 'reproduciendo': result['reproduciendo']}

    def _run(self):
        try:
            spec=importlib.util.find_spec('main')
            module=importlib.util.module_from_spec(spec)
            module._interfaz_inyectada=self.interface
            self.interface.module=module
            spec.loader.exec_module(module)
        except Exception as error:
            self.error=type(error).__name__
            self.event.emit({'kind':'fatal'})
        finally:self.stopped.emit()

    @Slot(str,result=bool)
    def submitText(self,text):
        text=text.strip()
        if not text or self._closed or not self._ready:return False
        if len(text)>4000:
            self.message.emit('EVA','El mensaje es demasiado largo. Divide la consulta en partes.');return False
        if self.interface.jobs.full():
            self.message.emit('EVA','Hay varias peticiones pendientes. Espera a que EVA termine.');return False
        self.interface.sequence+=1;job=self.interface.sequence
        self.message.emit('TÚ',text);self._pending+=1
        self.interface.jobs.put_nowait((job,'text',text));self._update_state();return True

    @Slot(result=bool)
    def listen(self):
        if not self.canListen:return False
        self.interface.sequence+=1;self._pending+=1
        self.interface.jobs.put_nowait((self.interface.sequence,'mic',None));self._update_state();return True

    @Slot(object)
    def _receive(self,event):
        if self._closed:
            if event.get('ack'):event['ack'].set()
            return
        kind=event['kind'];job=event.get('job',0)
        if kind=='metrics':
            self._metrics = event['data']
            self.metricsChanged.emit()
            return
        if kind=='player':
            self._update_player(event['data'])
            self.playerChanged.emit()
            return
        if kind=='player_done':
            self._player_pending = False
            result = event['data']
            if not result['exito']:
                self.playerNotice.emit(result['mensaje'])
            elif event['action'] == 'next' and not result.get('titulo'):
                if self._player:
                    self._player = {**self._player, 'titulo': '', 'artista': '', 'tituloPendiente': True}
                self.playerNotice.emit('Spotify aceptó saltar la canción. Todavía no confirmó el título.')
            else:
                self._update_player(result)
            self.playerChanged.emit()
            return
        if kind=='agenda':
            self._agenda_pending = False
            if self._agenda != event['data']:
                self._agenda = event['data']
                self.agendaChanged.emit()
            return
        if kind=='service':
            self._service_action = ''
            self._service_messages.update(event.get('notices', {}))
            if event.get('notice'):
                self._service_messages[event['action'].split('_', 1)[0]] = event['notice']
            self._refresh_services()
            if event['action'] == 'spotify_disconnect':
                self._player = {}
                self.playerChanged.emit()
            return
        if kind=='ready':self._ready=True
        elif kind=='message':self.message.emit(event['speaker'],event['text'])
        elif kind=='delivery':
            self.message.emit('EVA',event['text'])
            self.agendaNotice.emit(event['text'])
            event['ack'].set()
        elif kind=='alarm_notice':
            self.message.emit('EVA',event['text'])
            self.agendaNotice.emit(event['text'])
            self.refreshAgenda()
        elif kind=='phase':
            if job>=self._active_job:self._active_job=job;self._phase=event['phase']
        elif kind=='done':
            if job>=self._active_job:self._phase='PROCESANDO'
            self._pending=max(0,self._pending-1)
            self._refresh_services()
            self.refreshAgenda()
        elif kind=='speech':
            self._voice_ack=event['ack']
            if not self.voice.speak(event['text']):
                self.message.emit('EVA','No se pudo reproducir esta respuesta; el texto permanece en la conversación.')
                self._voice_finished()
        elif kind=='close':self.closeRequested.emit()
        elif kind=='fatal':
            self.message.emit('EVA','No se pudo iniciar el backend. Revisa las dependencias del entorno de EVA.')
            self._pending=0;self._ready=False
        self._update_state()

    @Slot()
    def _update_state(self):
        state=('HABLANDO' if self.voice.speaking else 'PROCESANDO' if self.voice.busy or self._voice_ack is not None
               else self._phase if self._pending else 'LISTA' if self._ready else 'PROCESANDO')
        self._state=state;self.changed.emit()

    @Slot()
    def _voice_finished(self):
        ack=self._voice_ack;self._voice_ack=None
        if ack is not None:ack.set()
        self._update_state()

    @Slot(str)
    def _voice_failed(self,message):
        if not self._closed:self.message.emit('EVA',message+' La respuesta escrita sigue disponible.')
        self._voice_finished()

    @Slot()
    def shutdown(self):
        if self._closed:return
        self._closed=True;self.interface.closed.set()
        self.voice.shutdown();self._voice_finished()
        self.closer=threading.Thread(target=self.interface.stop,name='EVA-close-Qt',daemon=True)
        self.closer.start()

    def join(self,timeout=8):
        if self.worker.is_alive():self.worker.join(timeout)
        if self.closer is not None:self.closer.join(timeout)
        if self.service_worker.is_alive():self.service_worker.join(timeout)
        if self.metrics_worker.is_alive():self.metrics_worker.join(timeout)
        return (not self.worker.is_alive() and not self.service_worker.is_alive() and not self.metrics_worker.is_alive()
                and (self.closer is None or not self.closer.is_alive()))
