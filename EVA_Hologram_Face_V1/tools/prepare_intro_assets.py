"""Offline intro data from the approved PNG. Never changes the source image.

QML loads the resulting tiny mask and deterministic point table; no pixel
sampling, file generation or nearest-point search runs in the application.
"""
import hashlib
import argparse
import json
import math
from pathlib import Path
import random
import tempfile
from PySide6.QtGui import QImage, QColor

ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true',help='Regenerate in a temporary folder and compare without replacing assets')
    args=parser.parse_args()
    source=ROOT/'assets/face-hologram.png'
    original=QImage(str(source))
    assert not original.isNull()
    # Same crop and PreserveAspectFit transform as HologramStage.qml.
    scale=min(530/1010,612/1198)
    left=-20+(530-1010*scale)/2
    def pixel(x,y):
        sx=max(0,min(original.width()-1,round(160+(x-left)/scale)))
        sy=max(0,min(original.height()-1,round(y/scale)))
        return original.pixelColor(sx,sy)

    candidates=[]
    for y in range(9,600,5):
        for x in range(-10,502,5):
            c=pixel(x,y)
            if c.alpha()<170:continue
            edge=min(pixel(x-7,y).alpha(),pixel(x+7,y).alpha(),pixel(x,y-7).alpha(),pixel(x,y+7).alpha())<120
            weight=1.35 if edge else 1+.15*c.blueF()
            candidates.append((x,y,weight,c.blueF()))
    assert len(candidates)>320
    rng=random.Random(5301)
    rng.shuffle(candidates)
    # Progressive spatial coverage: the first 112 points also cover the whole
    # silhouette, rather than just the top of a row-ordered image.
    distances=[1e9]*len(candidates)
    current=min(range(len(candidates)),key=lambda i:(candidates[i][0]-245)**2+(candidates[i][1]-250)**2)
    points=[]
    for n in range(320):
        x,y,weight,blue=candidates[current]
        points.append([round(x,2),round(y,2),round(blue,3),round(rng.random(),4)])
        for i,(cx,cy,cw,_) in enumerate(candidates):
            distances[i]=min(distances[i],(cx-x)**2+(cy-y)**2)
        current=max(range(len(candidates)),key=lambda i:distances[i]*candidates[i][2])
    expected=ROOT/'assets/intro'
    temporary=None
    if args.check:
        previews=ROOT/'previews';previews.mkdir(exist_ok=True)
        temporary=tempfile.TemporaryDirectory(prefix='intro-check-',dir=previews)
        out=Path(temporary.name).resolve()
        assert out.parent==previews.resolve()
    else:
        out=expected;out.mkdir(exist_ok=True)
    (out/'FaceParticles.js').write_text('.pragma library\n// Generated from the approved PNG; see tools/prepare_intro_assets.py.\nvar points = '+json.dumps(points,separators=(',',':'))+';\n',encoding='utf-8')

    # Broad, overlapping alpha islands follow image light/detail, with no
    # vertical ordering or hard scan line. The shader interpolates this map.
    mask=QImage(269,324,QImage.Format.Format_RGBA8888)
    for py in range(mask.height()):
        y=-24+(py+.5)*648/mask.height()
        for px in range(mask.width()):
            x=-24+(px+.5)*538/mask.width()
            c=pixel(x,y)
            field=.55+.105*math.cos(x/73+math.sin(y/130))+.085*math.sin(y/79+x/145)
            field+=.045*math.cos((x-y)/43)+.04*c.blueF()*c.alphaF()
            alpha=round(255*max(.33,min(.82,field)))
            mask.setPixelColor(px,py,QColor(255,255,255,alpha))
    assert mask.save(str(out/'materialization-mask.png'))
    metadata={'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
              'points':len(points),'low_quality_prefix':112,'minimum_source_alpha':170,
              'crop':[160,0,1010,1198],'image_box':[-20,0,530,612],
              'mask_source_rect':[-24,-24,538,648],
              'description':'Derived coordinates and soft alpha mask only; original artwork unchanged'}
    (out/'provenance.json').write_text(json.dumps(metadata,indent=2),encoding='utf-8')
    if args.check:
        try:
            for name in ('FaceParticles.js','materialization-mask.png','provenance.json'):
                assert (out/name).read_bytes()==(expected/name).read_bytes(),name+' differs from deterministic generation'
            print('PASS: all three prepared resources match deterministic regeneration; source PNG unchanged')
        finally:
            temporary.cleanup()
    print(json.dumps(metadata,indent=2))


if __name__=='__main__':main()
