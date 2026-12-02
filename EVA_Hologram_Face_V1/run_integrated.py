"""EVA real: holographic Qt UI, existing router/Whisper, real PCM speech."""
import argparse
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
if not getattr(sys, 'frozen', False):
    sys.path.insert(0, str(ROOT.parent))


def run_whisper_worker():
    # El ejecutable sin consola puede tener tuberías de Windows aunque CPython
    # no haya creado los flujos estándar. Solo el trabajador usa esas tuberías.
    import ctypes
    from ctypes import wintypes
    import msvcrt
    import os
    from whisper_control import _trabajador

    get_handle = ctypes.WinDLL('kernel32', use_last_error=True).GetStdHandle
    get_handle.argtypes = [wintypes.DWORD]
    get_handle.restype = wintypes.HANDLE
    for nombre, codigo, modo in (('stdin', -10, 'r'), ('stdout', -11, 'w')):
        if getattr(sys, nombre) is None:
            handle = get_handle(codigo)
            if handle in (None, ctypes.c_void_p(-1).value):
                return 1
            descriptor = msvcrt.open_osfhandle(handle, os.O_BINARY)
            setattr(sys, nombre, os.fdopen(descriptor, modo, encoding='utf-8'))
    _trabajador()
    return 0


def main():
    if getattr(sys, 'frozen', False):
        if sys.argv[1:] == ['--whisper-worker']:
            return run_whisper_worker()
        if sys.argv[1:2] == ['--speech-worker']:
            from speech_prepare import main as prepare_speech
            return prepare_speech(sys.argv[2:])

    from PySide6.QtCore import QUrl, QTimer
    from PySide6.QtGui import QGuiApplication, QFont, QIcon
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuickControls2 import QQuickStyle
    from run_demo import DemoFiles, center_window
    from startup_metrics import StartupMetrics
    from lip_sync_controller import LipSyncController
    from backend_adapter import BackendAdapter

    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--skip-intro',action='store_true')
    p.add_argument('--reduced-motion',action='store_true')
    p.add_argument('--intro-quality',choices=('auto','high','low'),default='auto')
    p.add_argument('--no-microphone',action='store_true',help='Texto y voz de salida; no abrir captura')
    p.add_argument('--no-reminder-service',action='store_true',help='No iniciar avisos automáticos; los comandos siguen disponibles')
    args=p.parse_args()
    if sys.platform == 'win32' and getattr(sys, 'frozen', False):
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            ctypes.c_wchar_p('ProyectoEVA.EVA')
        )
    app=QGuiApplication(sys.argv[:1]);app.setFont(QFont('Arial'));QQuickStyle.setStyle('Basic')
    app.setApplicationName('EVA')
    app.setWindowIcon(QIcon(str(ROOT / 'assets' / 'eva.ico')))
    voice=LipSyncController(app)
    backend=BackendAdapter(voice,app,start_services=not args.no_reminder_service,microphone=not args.no_microphone)
    engine=QQmlApplicationEngine();files=DemoFiles(app)
    engine.rootContext().setContextProperty('demoFiles',files)
    engine.setInitialProperties({'skipIntro':args.skip_intro,'reducedMotion':args.reduced_motion,
                                 'introQuality':args.intro_quality,'lipSync':voice,'integratedBackend':backend})
    engine.load(QUrl.fromLocalFile(str(ROOT/'qml/Main.qml')))
    if not engine.rootObjects():voice.shutdown();return 1
    window=engine.rootObjects()[0];center_window(window)
    intro=StartupMetrics(window)
    app.aboutToQuit.connect(backend.shutdown)
    # Connect the GUI first so early backend errors and messages cannot be lost.
    QTimer.singleShot(0,backend.start)
    result=app.exec();backend.shutdown();clean=backend.join();intro.finish();del engine
    if not clean:print('EVA cerró la interfaz; una operación externa no terminó dentro del plazo.',file=sys.stderr)
    return result if clean and not backend.error else 1


if __name__=='__main__':raise SystemExit(main())
