import QtQuick

GlassPanel {
    id: player
    objectName: "spotifyPlayer"
    property var backend: null
    property bool reducedMotion: false
    readonly property var track: backend ? backend.spotifyPlayer : ({})
    readonly property bool shown: !!track.titulo || !!track.tituloPendiente
    readonly property bool working: backend ? backend.spotifyPlayerBusy : false
    signal notice(string message)

    height: 104
    curvature: 18
    topColor: "#1c3b58"
    bottomColor: "#0b2034"
    opacity: shown ? 1 : 0
    visible: opacity > 0
    enabled: shown
    Behavior on opacity { enabled: !player.reducedMotion; NumberAnimation { duration: 180 } }

    Connections {
        target: player.backend
        function onPlayerNotice(message) { player.notice(message) }
    }

    Column {
        anchors.left: parent.left
        anchors.leftMargin: 15
        anchors.right: controls.left
        anchors.rightMargin: 10
        anchors.verticalCenter: parent.verticalCenter
        spacing: 3
        Text {
            width: parent.width
            text: player.track.dispositivo ? "Spotify · " + player.track.dispositivo : "Spotify"
            textFormat: Text.PlainText
            elide: Text.ElideRight
            color: "#7de1b4"
            font.pixelSize: 14
        }
        Text {
            objectName: "spotifyTrackTitle"
            width: parent.width
            text: player.track.titulo || (player.track.tituloPendiente ? "Título sin confirmar" : "")
            textFormat: Text.PlainText
            elide: Text.ElideRight
            color: "#f4f8ff"
            font.pixelSize: 20
            font.weight: Font.DemiBold
        }
        Text {
            width: parent.width
            text: player.track.artista || ""
            textFormat: Text.PlainText
            elide: Text.ElideRight
            color: "#b6cfe9"
            font.pixelSize: 15
        }
    }
    Row {
        id: controls
        anchors.right: parent.right
        anchors.rightMargin: 12
        anchors.verticalCenter: parent.verticalCenter
        spacing: 7
        IconButton {
            objectName: "spotifyPauseResume"
            width: 44; height: 44
            iconSize: 24; filled: true
            symbol: player.track.reproduciendo ? "pause" : "play"
            hint: player.track.reproduciendo ? "Pausar Spotify" : "Reanudar Spotify"
            enabled: !player.working
            onClicked: player.backend.controlSpotify(player.track.reproduciendo ? "pause" : "resume")
        }
        IconButton {
            objectName: "spotifyNext"
            width: 44; height: 44
            iconSize: 24; filled: true
            symbol: "next"
            hint: "Siguiente canción"
            enabled: !player.working
            onClicked: player.backend.controlSpotify("next")
        }
    }
}
