import QtQuick

Item {
    id: mouth
    objectName: "mouthAnimation"
    property bool active: false
    property bool reducedMotion: false
    property real opening: 0
    // 0 original, 1 MBP, 2 moderate, 3 A, 4 EI, 5 OU.
    property int viseme: 0
    readonly property bool allowed: active && !reducedMotion && opening > 0 && viseme > 0
    readonly property real portraitScale: Math.min((width+40)/1010,height*1.02/1198)
    readonly property real portraitLeft: -20+(width+40-1010*portraitScale)/2
    readonly property real portraitTop: (height*1.02-1198*portraitScale)/2
    // Same crop on every generated frame. Outside the oval only the approved
    // source is visible. The nose, eyes and head never move or get replaced.
    Image { id: mbpImage; visible:false; source:"../../assets/mouth/mbp.png"; sourceClipRect:Qt.rect(578,634,200,146) }
    Image { id: mediumImage; visible:false; source:"../../assets/mouth/medium.png"; sourceClipRect:Qt.rect(578,634,200,146) }
    Image { id: aImage; visible:false; source:"../../assets/mouth/a.png"; sourceClipRect:Qt.rect(578,634,200,146) }
    Image { id: eiImage; visible:false; source:"../../assets/mouth/ei.png"; sourceClipRect:Qt.rect(578,634,200,146) }
    Image { id: ouImage; visible:false; source:"../../assets/mouth/ou.png"; sourceClipRect:Qt.rect(578,634,200,146) }
    ShaderEffect {
        id: effect
        x:mouth.portraitLeft+(578-160)*mouth.portraitScale
        y:mouth.portraitTop+634*mouth.portraitScale
        width:200*mouth.portraitScale; height:146*mouth.portraitScale
        visible:amount>0 && !mouth.reducedMotion
        property var mbp:mbpImage
        property var medium:mediumImage
        property var vowelA:aImage
        property var ei:eiImage
        property var ou:ouImage
        property real wMbp:mouth.viseme===1?1:0
        property real wMedium:mouth.viseme===2?1:0
        property real wA:mouth.viseme===3?1:0
        property real wEi:mouth.viseme===4?1:0
        property real wOu:mouth.viseme===5?1:0
        property real amount:mouth.allowed?Math.min(1,mouth.opening*1.6):0
        Behavior on wMbp { NumberAnimation {duration:50} }
        Behavior on wMedium { NumberAnimation {duration:50} }
        Behavior on wA { NumberAnimation {duration:50} }
        Behavior on wEi { NumberAnimation {duration:50} }
        Behavior on wOu { NumberAnimation {duration:50} }
        // Opening comes pre-smoothed from the audio; no independent oscillation.
        fragmentShader:"../shaders/mouth.frag.qsb"
    }
}
