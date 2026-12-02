"""Audio-driven lip controller for the independent demo; no EVA imports."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import time
import wave
from PySide6.QtCore import QObject, Property, Signal, Slot, QProcess, QTimer, Qt, QBuffer, QIODevice
from PySide6.QtMultimedia import QAudioSink, QAudioFormat, QMediaDevices, QtAudio


class LipSyncController(QObject):
    changed=Signal()
    mouthChanged=Signal()
    prepared=Signal()
    playbackStarted=Signal()
    playbackFinished=Signal()
    failed=Signal(str)
    sampled=Signal(float,float,int)  # actual processed position, opening, approximate pose

    def __init__(self,parent=None):
        super().__init__(parent)
        self._busy=False; self._speaking=False; self._opening=0.; self._viseme=0
        self._message='F8: reproducir saludo · Esc: detener'
        self._ready=False; self._closed=False; self._paused=False
        self._sink=None; self._buffer=None; self._pcm=None; self.analysis=None
        self._directory=None; self._process=None; self._play_requested=False
        self._position=0.; self._started=False
        self._text=None
        self.poll=QTimer(self); self.poll.setTimerType(Qt.TimerType.PreciseTimer)
        self.poll.setInterval(16); self.poll.timeout.connect(self._sample)
        self.watchdog=QTimer(self); self.watchdog.setSingleShot(True)
        self.watchdog.setInterval(30000); self.watchdog.timeout.connect(self._timeout)

    busy=Property(bool,lambda self:self._busy,notify=changed)
    speaking=Property(bool,lambda self:self._speaking,notify=changed)
    opening=Property(float,lambda self:self._opening,notify=mouthChanged)
    viseme=Property(int,lambda self:self._viseme,notify=mouthChanged)
    message=Property(str,lambda self:self._message,notify=changed)
    ready=Property(bool,lambda self:self._ready,notify=changed)
    positionMs=Property(float,lambda self:self._position,notify=mouthChanged)

    @Slot(result=bool)
    def play(self):
        from speech_prepare import GREETING
        return self.speak(GREETING)

    @Slot(str,result=bool)
    def speak(self,text):
        if self._closed or self._busy: return False
        text=text.strip()
        if not text:return False
        if text!=self._text:
            self._ready=False;self._pcm=None;self.analysis=None
            if self._directory is not None:self._directory.cleanup();self._directory=None
            self._text=text
        self._busy=True; self._play_requested=True
        if self._ready:
            self._start_audio()
        else:
            self._message='Preparando voz de EVA…'; self.changed.emit()
            self._directory=tempfile.TemporaryDirectory(prefix='eva-lipsync-')
            text_file=Path(self._directory.name)/'response.txt'
            text_file.write_text(text,encoding='utf-8')
            self._process=QProcess(self)
            process=self._process
            process.finished.connect(lambda code,status:self._prepared(code,status) if self._process is process else None)
            process.errorOccurred.connect(lambda error:self._fail('No se pudo ejecutar el preparador de voz') if self._process is process and error==QProcess.ProcessError.FailedToStart else None)
            if getattr(sys, 'frozen', False):
                arguments = ['--speech-worker']
            else:
                arguments = ['-B', str(Path(__file__).with_name('speech_prepare.py'))]
            self._process.start(sys.executable, arguments + [
                '--output', self._directory.name, '--text-file', str(text_file)
            ])
            self.watchdog.start()
        return True

    def _prepared(self,code,status):
        self.watchdog.stop()
        if self._closed: return
        process=self._process; self._process=None
        process.deleteLater()
        if code or status!=QProcess.ExitStatus.NormalExit:
            self._fail('No se pudo preparar la voz. Comprueba que Windows tenga una voz SAPI5 disponible.')
            return
        try:
            base=Path(self._directory.name)
            self.analysis=json.loads((base/'analysis.json').read_text(encoding='utf-8'))
            with wave.open(str(base/'greeting.wav'),'rb') as wav:
                self._pcm=wav.readframes(wav.getnframes())
            if hashlib.sha256(self._pcm).hexdigest()!=self.analysis['pcm_sha256']:
                raise ValueError('El audio no coincide con el analizado')
            self._ready=True; self.prepared.emit()
            if self._play_requested: self._start_audio()
            else:
                self._busy=False;self._message='Voz detenida';self.changed.emit();self.playbackFinished.emit()
        except Exception as error:
            self._fail(str(error))

    def _release_audio(self):
        if self._sink is not None:
            self._sink.stateChanged.disconnect(self._audio_state)
            self._sink.reset(); self._sink.deleteLater(); self._sink=None
        if self._buffer is not None:
            self._buffer.close(); self._buffer.deleteLater(); self._buffer=None

    def _start_audio(self):
        self._release_audio()
        device=QMediaDevices.defaultAudioOutput()
        fmt=QAudioFormat(); fmt.setSampleRate(self.analysis['sample_rate'])
        fmt.setChannelCount(self.analysis['channels']); fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        if device.isNull() or not device.isFormatSupported(fmt):
            self._fail('La salida de audio no admite el PCM generado'); return
        self._buffer=QBuffer(self); self._buffer.setData(self._pcm); self._buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        self._sink=QAudioSink(device,fmt,self)
        self._sink.setBufferSize(int(fmt.bytesPerFrame()*fmt.sampleRate()*.04))
        self._sink.setVolume(1.0)
        self._sink.stateChanged.connect(self._audio_state)
        self._started=False; self._position=0.; self._play_requested=False
        self._message='Iniciando audio…'; self.changed.emit()
        self._sink.start(self._buffer)
        if self._paused: self._sink.suspend()
        self.poll.start()

    @Slot()
    def _audio_state(self):
        if self._closed or self._sink is None: return
        state=self._sink.state()
        if state==QtAudio.State.StoppedState and self._sink.error()!=QtAudio.Error.NoError:
            self._fail('Error de salida de audio: '+str(self._sink.error()))
        elif state==QtAudio.State.IdleState and self._buffer.atEnd():
            # QAudioSink has drained the PCM source; no second playback.
            self.stop()

    def _set_mouth(self,opening,pose):
        self._opening=opening; self._viseme=pose; self.mouthChanged.emit()

    def _sample(self):
        if self._sink is None or self._paused: return
        position=self._sink.processedUSecs()/1000
        self._position=min(position,self.analysis['duration_ms'])
        if self._sink.state()!=QtAudio.State.ActiveState or position<=0:
            self._set_mouth(0.,0); return
        if not self._started:
            self._started=True; self._speaking=True
            self._message='EVA hablando · Esc: detener'
            self.changed.emit(); self.playbackStarted.emit()
        elif not self._speaking:
            self._speaking=True; self._message='EVA hablando · Esc: detener'; self.changed.emit()
        index=min(len(self.analysis['frames'])-1,int(position/self.analysis['hop_ms']))
        rms,opening,pose=self.analysis['frames'][index]
        if rms<self.analysis['threshold']: opening=0.; pose=0
        self._set_mouth(opening,pose)
        self.sampled.emit(position,opening,pose)

    @Slot(bool)
    def setPaused(self,value):
        self._paused=value
        if self._sink is None: return
        if value:
            self._sink.suspend(); self._speaking=False; self._set_mouth(0.,0)
            self._message='Voz pausada al minimizar'; self.changed.emit()
        else:
            self._sink.resume()

    @Slot()
    def stop(self):
        was_busy=self._busy
        self._play_requested=False; self.poll.stop(); self._release_audio()
        self._speaking=False; self._set_mouth(0.,0)
        # A synthesis in flight may finish into the single reusable cache.
        self._busy=self._process is not None and self._process.state()!=QProcess.ProcessState.NotRunning
        self._message='Preparando voz…' if self._busy else 'F8: repetir saludo · Esc: detener'
        self.changed.emit()
        if was_busy and not self._busy: self.playbackFinished.emit()

    def _fail(self,message):
        # Ignore late completion from failed synthesis on the next response.
        process=self._process; self._process=None
        if process is not None:
            if process.state()!=QProcess.ProcessState.NotRunning:
                process.finished.connect(process.deleteLater)
                process.kill()
            else:process.deleteLater()
        self.stop(); self._busy=False; self._message=message; self.changed.emit(); self.failed.emit(message)

    def _timeout(self):
        self._fail('La preparación de voz superó 30 segundos')

    @Slot()
    def shutdown(self):
        if self._closed: return
        self._closed=True; self.watchdog.stop(); self.poll.stop(); self._release_audio()
        self._speaking=False;self._busy=False;self._set_mouth(0.,0)
        if self._process is not None and self._process.state()!=QProcess.ProcessState.NotRunning:
            self._process.kill(); self._process.waitForFinished(1000)
        if self._directory is not None:
            folder=Path(self._directory.name).resolve()
            assert folder.parent==Path(tempfile.gettempdir()).resolve() and folder.name.startswith('eva-lipsync-')
            self._directory.cleanup(); self._directory=None
        self._pcm=None; self.analysis=None
