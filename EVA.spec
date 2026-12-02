# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

from huggingface_hub import snapshot_download
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs


root = Path(SPECPATH).resolve()
gui = root / 'EVA_Hologram_Face_V1'
model_files = ('config.json', 'model.bin', 'tokenizer.json', 'vocabulary.txt', 'README.md')
model = root / 'build' / 'whisper-small'
if not all((model / name).is_file() for name in model_files):
    snapshot_download(
        'Systran/faster-whisper-small',
        revision='536b0662742c02347bc0e980a01041f333bce120',
        allow_patterns=list(model_files),
        local_dir=model,
        token=False,
    )

datas = [
    (str(gui / 'qml'), 'qml'),
    (str(gui / 'assets'), 'assets'),
    (str(root / 'eva_inteligencia' / 'modelos'), 'eva_inteligencia/modelos'),
]
datas += [(str(model / name), 'whisper-small') for name in model_files]
datas += collect_data_files('faster_whisper')  # Incluye el modelo de detección de voz.

a = Analysis(
    [str(gui / 'run_integrated.py')],
    pathex=[str(root), str(gui)],
    binaries=collect_dynamic_libs('ctranslate2'),
    datas=datas,
    hiddenimports=[
        'main',
        'pyttsx3.drivers.sapi5',
        'sklearn.feature_extraction.text',
        'sklearn.linear_model._logistic',
        'sklearn.pipeline',
    ],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='EVA', console=False, upx=False,
          icon=str(gui / 'assets' / 'eva.ico'))
app = COLLECT(exe, a.binaries, a.datas, name='EVA', upx=False)
