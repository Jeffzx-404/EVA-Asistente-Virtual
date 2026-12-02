"""Isolated SAPI5 synthesis and PCM analysis. Never plays audio or imports EVA."""
import argparse
from array import array
import hashlib
import json
import math
from pathlib import Path
import sys
import time
import unicodedata
import wave

GREETING = 'Hola, soy EVA, tu asistente virtual. Estoy lista para ayudarte.'


def analyze_wav(path, text):
    with wave.open(str(path), 'rb') as wav:
        rate, channels, width, count = wav.getframerate(), wav.getnchannels(), wav.getsampwidth(), wav.getnframes()
        if wav.getcomptype() != 'NONE' or width != 2 or channels not in (1, 2):
            raise ValueError('Se requiere WAV PCM16 mono/estéreo válido')
        raw = wav.readframes(count)
    if not 8000 <= rate <= 96000 or count < rate // 2 or len(raw) != count * channels * 2:
        raise ValueError('WAV incompleto o duración inválida')
    samples = array('h'); samples.frombytes(raw)
    if sys.byteorder != 'little': samples.byteswap()
    hop = max(1, round(rate * .01))
    rms = []
    for start in range(0, count, hop):
        block = samples[start*channels:min(count,start+hop)*channels]
        rms.append(math.sqrt(sum(s*s for s in block)/len(block))/32768)
    peak = max(rms)
    if peak < .005:
        raise ValueError('El WAV no contiene voz audible suficiente')
    threshold = max(.0018, peak * .025)
    voiced = [r >= threshold for r in rms]
    high = sorted(rms)[int(.95*(len(rms)-1))]
    # Text hints distributed ONLY over detected voiced samples. This is not
    # phoneme recognition or forced alignment; PCM controls the silence gate.
    normalized = ''.join(c for c in unicodedata.normalize('NFD',text.lower()) if not unicodedata.combining(c))
    hints = []
    for c in normalized:
        pose = 1 if c in 'mbp' else 3 if c == 'a' else 4 if c in 'ei' else 5 if c in 'ou' else 2 if c.isalpha() else 0
        if pose:
            hints.extend([pose] * (3 if c in 'aeiou' else 2))
    hints = hints or [2]
    total = max(1,sum(voiced)); seen = 0; level = 0; frames = []
    for i,(energy,gate) in enumerate(zip(rms,voiced)):
        target = min(1,max(0,(energy-threshold)/max(.001,high-threshold))) ** .65 if gate else 0
        # Attack 20 ms, release 35 ms; hard silence gate prevents residual motion.
        coefficient = 1-math.exp(-hop/rate/(.020 if target>level else .035))
        level += coefficient*(target-level)
        if not gate: level=0
        # Audio look-ahead, not a free-running timer: approach rest BEFORE
        # the measured silence starts, avoiding a pop at the hard silence gate.
        if gate and i+1<len(voiced) and not voiced[i+1]: level*=.2
        elif gate and i+2<len(voiced) and not voiced[i+2]: level*=.55
        pose = hints[min(len(hints)-1,int(seen/total*len(hints)))] if gate else 0
        if gate: seen+=1
        frames.append([round(energy,6),round(level,5),pose])
    return {'sample_rate':rate,'channels':channels,'sample_width':width,'samples':count,
            'duration_ms':count*1000/rate,'hop_ms':hop*1000/rate,'threshold':threshold,
            'pcm_sha256':hashlib.sha256(raw).hexdigest(),'frames':frames,
            'visemes':'Text hints over voiced PCM; not phoneme recognition',
            'silence_frames':len(voiced)-sum(voiced)}


def prepare(directory, text=GREETING):
    import pyttsx3
    started=time.perf_counter()
    directory=Path(directory); directory.mkdir(parents=True,exist_ok=True)
    engine=pyttsx3.init('sapi5')
    voices=engine.getProperty('voices')
    if not voices: raise RuntimeError('Windows no tiene una voz SAPI5 disponible')
    voice=voices[0]
    engine.setProperty('voice',voice.id)
    engine.setProperty('rate',170)
    engine.setProperty('volume',1.0)
    path=directory/'greeting.wav'
    try:
        engine.save_to_file(text,str(path.resolve()))
        engine.runAndWait()
    finally:
        engine.stop()
    # save_to_file returning is not success: validate headers, PCM and energy.
    result=analyze_wav(path,text)
    result.update(text=text,voice_id=voice.id,voice_name=voice.name,rate=170,volume=1.0,
                  preparation_seconds=round(time.perf_counter()-started,3),method='pyttsx3  SAPI5 save_to_file')
    (directory/'analysis.json').write_text(json.dumps(result,ensure_ascii=False),encoding='utf-8')
    return result


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--text-file',type=Path,help='UTF-8 response supplied by the Qt adapter')
    args=parser.parse_args(argv)
    result=prepare(args.output,args.text_file.read_text(encoding='utf-8') if args.text_file else GREETING)
    print(json.dumps({k:v for k,v in result.items() if k!='frames'},ensure_ascii=True,indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
