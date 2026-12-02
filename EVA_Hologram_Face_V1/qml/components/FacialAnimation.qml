import QtQuick

Item {
    id: face
    objectName: "facialAnimation"
    // Reusable visual contract. Future backend events may request a blink;
    // expressions and lip movement are deliberately not implemented in V1.
    property bool active: false
    property bool paused: false
    property bool reducedMotion: false
    property bool lowQuality: false
    property real intensity: 1
    readonly property string supportedExpression: "neutral"
    readonly property bool ready: leftTexture.status === Image.Ready && rightTexture.status === Image.Ready
    readonly property bool permitted: active && !reducedMotion && ready
    readonly property bool animating: permitted && !paused
    property real closure: 0
    property real phase: 0
    property real presence: 0
    property int blinkCount: 0
    property int nextBlinkMs: 3600
    property bool doublePending: false
    signal blinkStarted()
    signal blinkCompleted()

    // Exact mapping used by HologramStage's PreserveAspectFit image and crop.
    readonly property real portraitScale: Math.min((width + 40) / 1010, height * 1.02 / 1198)
    readonly property real portraitLeft: -20 + (width + 40 - 1010 * portraitScale) / 2
    readonly property real portraitTop: (height * 1.02 - 1198 * portraitScale) / 2
    readonly property real gain: Math.max(0, Math.min(1, intensity))

    function scheduleNext() {
        if (!animating) return
        // Low-probability second blink, otherwise 3.2–6.8 s of rest.
        if (doublePending) {
            nextBlinkMs = 180 + Math.round(Math.random() * 100)
            doublePending = false
        } else {
            nextBlinkMs = 3200 + Math.round(Math.random() * 3600)
            doublePending = Math.random() < 0.12
        }
        waiting.restart()
    }
    function requestBlink() {
        if (!animating || blink.running) return false
        waiting.stop()
        blinkCount++
        blinkStarted()
        blink.start()
        return true
    }
    onPermittedChanged: {
        if (permitted) {
            fadeIn.restart()
            nextBlinkMs = 2800 + Math.round(Math.random() * 1400)
            if (!paused) waiting.restart()
        } else {
            waiting.stop()
            blink.stop()
            fadeIn.stop()
            closure = 0
            presence = 0
            doublePending = false
        }
    }
    // Minimization cancels only the waiting timer; an active blink resumes
    // from its frozen position. No catch-up or immediate blink on restoration.
    onPausedChanged: {
        if (paused) waiting.stop()
        else if (permitted && !blink.running) scheduleNext()
    }
    NumberAnimation {
        id: fadeIn; target: face; property: "presence"; from: 0; to: 1
        duration: 1200; easing.type: Easing.InOutSine; paused: running && face.paused
    }
    Timer { id: waiting; interval: face.nextBlinkMs; onTriggered: face.requestBlink() }
    SequentialAnimation {
        id: blink
        paused: running && face.paused
        NumberAnimation { target: face; property: "closure"; to: 1; duration: 92; easing.type: Easing.InOutSine }
        PauseAnimation { duration: 32 }
        NumberAnimation { target: face; property: "closure"; to: 0; duration: 152; easing.type: Easing.InOutSine }
        onFinished: { face.blinkCompleted(); face.scheduleNext() }
    }
    NumberAnimation {
        target: face; property: "phase"; from: 0; to: Math.PI * 2; duration: 9200
        loops: Animation.Infinite; running: face.permitted; paused: running && face.paused
    }
    Component.onDestruction: { waiting.stop(); blink.stop() }

    // Cropped textures: the generated image never replaces the portrait.
    Image {
        id: leftTexture; visible: false; asynchronous: true
        source: "../../assets/facial/closed-eyes-source.png"
        sourceClipRect: Qt.rect(486, 452, 158, 96)
    }
    Image {
        id: rightTexture; visible: false; asynchronous: true
        source: "../../assets/facial/closed-eyes-source.png"
        sourceClipRect: Qt.rect(701, 451, 158, 96)
    }
    Repeater {
        model: 2
        ShaderEffect {
            required property int index
            objectName: "eyelid-" + index
            x: face.portraitLeft + ((index === 0 ? 486 : 701) - 160) * face.portraitScale
            y: face.portraitTop + (index === 0 ? 452 : 451) * face.portraitScale
            width: 158 * face.portraitScale; height: 96 * face.portraitScale
            opacity: face.presence
            visible: opacity > 0 && !face.reducedMotion
            property var closedEye: index === 0 ? leftTexture : rightTexture
            property real closure: face.closure
            property real eyeLight: face.gain * (0.018 + 0.012 * Math.sin(face.phase))
            fragmentShader: "../shaders/eyelid.frag.qsb"
        }
    }
    // Small cached sprites; only transforms/opacity animate in the scene graph.
    Repeater {
        model: face.lowQuality ? 5 : 10
        Item {
            required property int index
            readonly property real angle: (index / (face.lowQuality ? 5 : 10)) * Math.PI * 2
            x: face.width / 2 + Math.cos(angle) * 188 + Math.sin(face.phase + index) * 2
            y: 270 + Math.sin(angle) * 210 + Math.cos(face.phase + index * 1.7) * 2.5
            width: 12; height: 12
            opacity: face.presence * face.gain * (0.10 + 0.05 * Math.sin(face.phase + index))
            visible: opacity > 0 && !face.reducedMotion
            Canvas {
                anchors.fill: parent
                onPaint: {
                    const c = getContext("2d"); c.reset()
                    const g = c.createRadialGradient(6, 6, 0, 6, 6, 6)
                    g.addColorStop(0, "#d6f8ff"); g.addColorStop(.22, "#47c7ff"); g.addColorStop(1, "transparent")
                    c.fillStyle = g; c.fillRect(0, 0, 12, 12)
                }
            }
        }
    }
}
