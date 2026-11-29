import QtQuick
import QtQuick.Controls
import QtQuick.Effects
import "../../assets/intro/FaceParticles.js" as FaceData

Item {
    id: intro
    objectName: "startupSequence"
    // A reveal of the existing transparent 2D artwork, not a 3D reconstruction.
    property Item portraitSource
    property real portraitX: 0
    property real portraitY: 0
    property real uiScale: 1
    property bool paused: false
    property bool lowQuality: false
    property real progress: 0
    property bool hasStarted: false
    property bool hasFinished: false
    readonly property real seconds: progress * 5.6
    readonly property real reveal: ramp(1.2, 4.15)
    readonly property real panels: ramp(4.55, 5.6)
    readonly property real pulse: Math.sin(Math.PI * ramp(3.95, 4.85))
    onSecondsChanged:if(particles && seconds<4.35)particles.schedulePaint()
    onLowQualityChanged:if(particles)particles.schedulePaint()
    signal started()
    signal finished(bool skipped)

    function ramp(a, b) {
        const t = Math.max(0, Math.min(1, (seconds-a)/(b-a)))
        return t*t*(3-2*t)
    }
    function start() {
        if (hasStarted || hasFinished) return
        hasStarted = true
        started()
        timeline.start()
    }
    function finish(skipped) {
        if (hasFinished) return
        hasFinished = true
        timeline.stop()
        finished(skipped)
    }
    // The host starts after the first presented frame and the image load.
    // This keeps initial texture/shader preparation out of the moving reveal.
    Component.onDestruction: timeline.stop()
    NumberAnimation {
        id: timeline
        target: intro; property: "progress"; from: 0; to: 1; duration: 5600
        paused: intro.paused
        onFinished: intro.finish(false)
    }

    // Only this dark curtain fades. The real controls remain in the same window.
    Rectangle { anchors.fill: parent; color: "#030916"; opacity: 1-intro.panels }
    MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onWheel: wheel => wheel.accepted=true }

    EvaMark {
        wordmark: true; width: 275; height: 90
        anchors.centerIn: parent
        scale: Math.min(1, intro.width/1100)
        opacity: Math.max(.001,intro.ramp(0, .8)*(1-intro.ramp(.95, 1.95)))
    }

    Item {
        id: portraitSpace
        x: intro.portraitX; y: intro.portraitY
        width: 490; height: 600; scale: intro.uiScale
        transformOrigin: Item.TopLeft
        Canvas {
            x: -85; y: -20; width: 660; height: 660
            opacity: (.12*intro.reveal + .28*intro.pulse)*(1-intro.panels)
            // Painted once; the scene graph animates opacity, not the Canvas.
            onPaint: {
                const c=getContext("2d"); c.reset()
                const g=c.createRadialGradient(330,330,0,330,330,330)
                g.addColorStop(0,"#49b5ed"); g.addColorStop(.48,"#2f268a"); g.addColorStop(1,"transparent")
                c.fillStyle=g; c.fillRect(0,0,width,height)
            }
        }
        ShaderEffectSource {
            id: portraitTexture
            sourceItem: intro.portraitSource
            // Include the image and orbital glow that extend outside the Item.
            sourceRect: Qt.rect(-24,-24,538,648)
            textureSize: Qt.size(intro.lowQuality?538:808,intro.lowQuality?648:972)
            hideSource: true; live: true; visible: false
        }
        Image {
            id: revealMask
            source: "../../assets/intro/materialization-mask.png"
            visible: false; smooth: true
        }
        MultiEffect {
            x: -24; y: -24; width: 538; height: 648
            source: portraitTexture
            maskEnabled: true; maskSource: revealMask
            maskThresholdMin: 1-intro.reveal
            maskSpreadAtMin: .34
            brightness: .04*(1-intro.reveal)+.05*intro.pulse
            opacity: Math.max(.001,intro.ramp(1.1,2.7))
        }
        // Very faint light only at the materialization frontier. No blur;
        // both passes share the same portrait texture and static alpha mask.
        MultiEffect {
            x: -24; y: -24; width: 538; height: 648
            source: portraitTexture
            maskEnabled: true; maskSource: revealMask
            maskThresholdMin: 1-intro.reveal
            maskThresholdMax: Math.min(1,1-intro.reveal+.13)
            maskSpreadAtMin: .18; maskSpreadAtMax: .18
            colorization: 1; colorizationColor: "#76cfff"
            brightness: .1
            opacity: .12*Math.sin(Math.PI*intro.reveal)*intro.ramp(.9,1.9)
            visible: !intro.lowQuality
        }
        // A soft pulse on the pedestal, without distorting the face.
        Rectangle {
            width: 300+120*intro.ramp(3.95,4.85); height: width*.14
            anchors.horizontalCenter: parent.horizontalCenter; y: 550-height/2
            radius: width/2; color: "transparent"; border.color: "#6de6ff"; border.width: 2
            opacity: intro.pulse*.65*(1-intro.panels)
        }
        Canvas {
            id:particles;objectName:"materializationParticles"
            x:-170;y:0;width:664;height:656;scale:1.25;transformOrigin:Item.TopLeft
            visible:intro.seconds<4.35
            renderStrategy:Canvas.Threaded
            property bool paintPending:false
            function schedulePaint(){
                if(!available || paintPending || !visible)return
                paintPending=true
                requestPaint()
            }
            onPainted:paintPending=false
            // Only one outstanding raster batch; never queue stale frames.
            // One raster batch replaces hundreds of changing QML objects.
            // No shadows, gradients or allocations per individual particle.
            onPaint:{
                const c=getContext("2d");c.reset();c.scale(.8,.8);c.translate(170,0)
                const seconds=intro.seconds, data=FaceData.points
                const count=intro.lowQuality?112:data.length
                function smooth(a,b){const t=Math.max(0,Math.min(1,(seconds-a)/(b-a)));return t*t*(3-2*t)}
                function dot(x,y,r){c.beginPath();c.arc(x,y,r,0,Math.PI*2);c.fill()}
                for(let i=0;i<count;i++){
                    const p=data[i],seed=p[3],end=1.65+seed*.95
                    const travel=smooth(.45+seed*.4,end)
                    const arrival=smooth(end-.18,end)*(1-smooth(end+.04,end+.48))
                    const side=p[0]<245?-1:1
                    const x=p[0]+side*(55+seed*95)*(1-travel)+Math.sin(travel*Math.PI)*12*side
                    const y=p[1]+(80+seed*120)*(1-travel)
                    const alpha=smooth(.35+seed*.25,1.05+seed*.2)*(1-smooth(3.05+seed*.35,4.25))*(.55+arrival*.45)
                    if(alpha<.005)continue
                    const r=(1.8+p[2]*1.1+arrival*.9)/2
                    c.fillStyle=i%3===0?"#a278ff":"#58dfff"
                    c.globalAlpha=alpha*(.08+.12*arrival);dot(x,y,r*3)
                    c.globalAlpha=alpha;dot(x,y,r)
                    if(arrival>.01){c.fillStyle="#e8faff";c.globalAlpha=alpha*arrival*.8;dot(x,y,r*.5)}
                }
            }
        }
    }
    Button {
        objectName: "skipIntroButton"
        anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.margins: 24
        width: 130; height: 38; text: "Omitir intro"
        Accessible.name: text
        background: Rectangle { radius: 16; color: "#b00c1b31"; border.color: "#526984" }
        contentItem: Text { text: parent.text; color: "#c4d3e8"; font.pixelSize: 14; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
        onClicked: intro.finish(true)
    }
    Shortcut { sequence: "Escape"; onActivated: intro.finish(true) }
}
