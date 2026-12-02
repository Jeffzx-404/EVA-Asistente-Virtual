"""Measure presented Qt frames during the intro; never force extra repaints."""
import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import statistics
import sys
import time

from PySide6.QtCore import QObject, Qt, Slot
from PySide6.QtGui import QWindow


def working_set_mb():
    """Current resident memory on Windows, without an extra dependency."""
    if sys.platform != 'win32':
        return None
    class Counters(ctypes.Structure):
        _fields_ = [('cb',wintypes.DWORD),('PageFaultCount',wintypes.DWORD)] + [
            (name,ctypes.c_size_t) for name in ('PeakWorkingSetSize','WorkingSetSize',
            'QuotaPeakPagedPoolUsage','QuotaPagedPoolUsage','QuotaPeakNonPagedPoolUsage',
            'QuotaNonPagedPoolUsage','PagefileUsage','PeakPagefileUsage')]
    counters = Counters()
    counters.cb = ctypes.sizeof(counters)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    psapi = ctypes.WinDLL('psapi', use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE,ctypes.POINTER(Counters),wintypes.DWORD]
    if psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(),ctypes.byref(counters),counters.cb):
        return round(counters.WorkingSetSize/1048576,2)
    return None


class StartupMetrics(QObject):
    """Queued GUI-thread observer, also responsible for one-way auto quality."""
    def __init__(self, window, output=None):
        super().__init__(window)
        self.window = window
        self.output = Path(output) if output else None
        self.active = False
        self.created_at = time.perf_counter()
        self.frames = []
        self.intervals = []
        self.phase_intervals = {}
        self.previous = None
        self.paused_at = None
        self.paused_seconds = 0
        self.samples = []
        self.warmup_frames = 0
        self.report = {'result':'not_started', 'method':'QQuickWindow.frameSwapped, queued to GUI thread; no forced repaints',
                       'requested_quality':window.property('introQuality'), 'adaptations':[]}
        window.introStarted.connect(self.begin)
        window.introCompleted.connect(self.complete)
        window.frameSwapped.connect(self.frame, Qt.ConnectionType.QueuedConnection)
        window.visibilityChanged.connect(self.visibility_changed)

    @Slot()
    def begin(self):
        if self.active or self.report['result'] != 'not_started':
            return
        # The QML timeline starts only after this synchronous slot returns.
        # Prepare Windows memory counters before the animation stopwatch.
        self.samples.append(working_set_mb())
        self.bucket_frames = 0
        self.slow_windows = 0
        self.report.update(result='running', logical_size=[self.window.width(),self.window.height()],
                           dpr=self.window.devicePixelRatio(), refresh_hz=self.window.screen().refreshRate(),
                           preparation_seconds=round(time.perf_counter()-self.created_at,3))
        self.start = self.bucket_start = time.perf_counter()
        self.cpu_start = time.process_time()
        self.active = True
        self.visibility_changed(self.window.visibility())

    @Slot(QWindow.Visibility)
    def visibility_changed(self, visibility):
        if not self.active:
            return
        now = time.perf_counter()
        if visibility == QWindow.Visibility.Minimized:
            if self.paused_at is None:
                self.paused_at = now
        elif self.paused_at is not None:
            self.paused_seconds += now-self.paused_at
            self.paused_at = None
        self.previous = None
        self.bucket_start = now
        self.bucket_frames = 0

    @Slot()
    def frame(self):
        if not self.active and self.report['result']=='not_started' and self.window.property('introRunning'):
            portrait = self.window.findChild(QObject,'facePortrait')
            if portrait is not None and portrait.property('progress')==1.0:
                self.warmup_frames += 1
                if self.warmup_frames<3:
                    # Only two preparation frames, while the curtain is dark.
                    # No update() is requested during the measured sequence.
                    self.window.update()
                else:
                    self.window.startIntro()
            return
        if not self.active or self.paused_at is not None:
            return
        now = time.perf_counter()
        self.frames.append(now)
        seconds = self.window.property('introProgress')*5.6
        phase = 'logo' if seconds<1.1 else 'particles' if seconds<1.7 else 'reveal' if seconds<4.15 else 'pulse' if seconds<4.55 else 'panels'
        if self.previous is not None:
            interval = (now-self.previous)*1000
            self.intervals.append(interval)
            self.phase_intervals.setdefault(phase,[]).append(interval)
        self.previous = now
        self.bucket_frames += 1
        elapsed = now-self.bucket_start
        if elapsed >= .75:
            fps = self.bucket_frames/elapsed
            self.samples.append(working_set_mb())
            self.consider_quality(fps,seconds)
            self.bucket_start = now
            self.bucket_frames = 0

    def consider_quality(self, fps, seconds):
        self.slow_windows = self.slow_windows+1 if fps<48 else 0
        if (self.slow_windows>=2 and self.window.property('introQuality')=='auto'
                and not self.window.property('introLowQuality')):
            self.window.setProperty('introLowQuality',True)
            self.report['adaptations'].append({'at_seconds':round(seconds,3),'observed_fps':round(fps,2),'quality':'low'})

    @Slot(bool)
    def complete(self, skipped=False):
        self.finish('skipped' if skipped else 'completed')

    def finish(self, result='closed'):
        if self.report['result'] not in ('not_started','running'):
            return self.report
        if self.active:
            now = time.perf_counter()
            paused = self.paused_seconds+(now-self.paused_at if self.paused_at is not None else 0)
            elapsed = now-self.start
            intervals = self.intervals
            memory = [s for s in self.samples+[working_set_mb()] if s is not None]
            self.report.update(result=result, duration_seconds=round(elapsed,3), paused_seconds=round(paused,3),
                active_seconds=round(elapsed-paused,3), frames=len(self.frames),
                first_frame_delay_ms=round((self.frames[0]-self.start)*1000,2) if self.frames else None,
                completion_tail_ms=round((now-self.frames[-1])*1000,2) if self.frames else None,
                fps=round(1000/statistics.mean(intervals),2) if intervals else 0,
                fps_over_active_duration=round(len(self.frames)/max(.001,elapsed-paused),2),
                frame_ms_p95=round(sorted(intervals)[int(.95*(len(intervals)-1))],2) if intervals else None,
                frame_ms_max=round(max(intervals),2) if intervals else None,
                intervals_over_25_ms=sum(ms>25 for ms in intervals),
                intervals_over_33_ms=sum(ms>1000/30 for ms in intervals),
                intervals_over_50_ms=sum(ms>50 for ms in intervals),
                cpu_one_core_percent=round(100*(time.process_time()-self.cpu_start)/elapsed,2),
                memory_start_mb=memory[0] if memory else None,
                memory_peak_sample_mb=max(memory) if memory else None,
                final_quality='low' if self.window.property('introLowQuality') else 'high',
                phases={name:{'frames':len(values),'fps':round(1000/statistics.mean(values),2)}
                        for name,values in self.phase_intervals.items()})
        else:
            self.report['result']='skipped_before_start'
        self.active = False
        if self.output:
            self.output.parent.mkdir(parents=True,exist_ok=True)
            self.output.write_text(json.dumps(self.report,indent=2),encoding='utf-8')
        return self.report
