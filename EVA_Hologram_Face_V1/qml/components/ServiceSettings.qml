import QtQuick
import QtQuick.Controls

ScrollView {
    id: settings
    objectName: "serviceSettings"
    property var backend: null
    readonly property var spotify: backend ? (backend.services.spotify || {}) : ({})
    readonly property var gemini: backend ? (backend.services.gemini || {}) : ({})
    readonly property var savedSpotify: spotify.configuracion || ({})
    readonly property string action: backend ? backend.serviceAction : "loading"
    readonly property bool idle: action === ""
    readonly property bool validClientId: /^[0-9a-fA-F]{32}$/.test(clientId.text.trim())
    readonly property string muted: "#b9cde7"
    readonly property string ink: "#edf5ff"
    contentWidth: availableWidth
    clip: true
    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
    palette.text: ink
    palette.buttonText: ink
    palette.base: "#09182e"
    palette.button: "#233d62"
    palette.highlight: "#3672a5"
    palette.placeholderText: "#a0b6d1"

    component ServiceTab: TabButton {
        id: tab
        font.pixelSize: 17
        background: Rectangle {
            radius: 9
            color: tab.checked ? "#254b73" : "#13253f"
            border.color: tab.activeFocus ? "#a2e1f5" : tab.checked ? "#5aa1cc" : "#344b67"
        }
        contentItem: Text {
            text: tab.text
            color: tab.checked ? settings.ink : settings.muted
            font: tab.font
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }
    }

    Column {
        width: settings.availableWidth - 8
        spacing: 11

        TabBar {
            id: tabs
            objectName: "serviceTabs"
            width: parent.width
            spacing: 6
            background: Rectangle { color: "transparent" }
            ServiceTab { text: "Spotify" }
            ServiceTab { text: "Gemini" }
        }

        Column {
            width: parent.width
            spacing: 11
            visible: tabs.currentIndex === 0
            Text {
                width: parent.width
                text: settings.action === "spotify_connect" ? "Autoriza Spotify en el navegador cuando se abra."
                      : settings.spotify.notice || settings.spotify.mensaje || "Cargando configuración…"
                textFormat: Text.PlainText
                color: settings.spotify.estado === "conectado" ? "#70e0b4" : settings.muted
                wrapMode: Text.Wrap
                font.pixelSize: 16
            }
            Text {
                width: parent.width
                text: "Abre el panel de Spotify. En tu app, entra en Settings y copia el campo Client ID. Registra también la dirección de retorno que aparece abajo."
                color: settings.muted
                wrapMode: Text.Wrap
                font.pixelSize: 16
            }
            Row {
                spacing: 8
                Button {
                    text: "Abrir panel de Spotify"
                    onClicked: Qt.openUrlExternally("https://developer.spotify.com/dashboard")
                }
                Button {
                    text: "Abrir reproductor web"
                    onClicked: Qt.openUrlExternally("https://open.spotify.com/")
                }
            }
            Row {
                width: parent.width
                spacing: 8
                Button {
                    id: copyRedirect
                    text: "Copiar dirección"
                    onClicked: {
                        redirect.selectAll()
                        redirect.copy()
                        redirect.deselect()
                    }
                }
                TextField {
                    id: redirect
                    objectName: "spotifyRedirect"
                    width: parent.width - copyRedirect.width - parent.spacing
                    text: settings.savedSpotify.redirect_uri || (settings.backend ? settings.backend.spotifyRedirect : "")
                    Accessible.name: "Dirección de retorno de Spotify"
                    enabled: settings.idle
                    selectByMouse: true
                }
            }
            TextField {
                id: clientId
                objectName: "spotifyClientId"
                width: parent.width
                text: settings.savedSpotify.client_id || ""
                placeholderText: "Pega el Client ID de Spotify"
                Accessible.name: "Client ID de Spotify"
                enabled: settings.idle
                selectByMouse: true
                maximumLength: 80
            }
            Text {
                width: parent.width
                visible: clientId.text.trim() !== "" && !settings.validClientId
                text: "Copia el Client ID completo desde Settings. Tiene 32 caracteres, con números y letras de la A a la F."
                color: "#ffd6a2"
                font.pixelSize: 16
                wrapMode: Text.Wrap
            }
            Row {
                spacing: 8
                Button {
                    objectName: "spotifyConnect"
                    text: "Guardar y conectar"
                    enabled: settings.idle && settings.validClientId
                    onClicked: settings.backend.configureService("spotify_connect", clientId.text, redirect.text)
                }
                Button {
                    text: "Desconectar Spotify"
                    enabled: settings.idle && !!settings.spotify.configuracion
                    onClicked: settings.backend.configureService("spotify_disconnect", "", "")
                }
            }
        }

        Column {
            width: parent.width
            spacing: 11
            visible: tabs.currentIndex === 1
            Text {
                width: parent.width
                text: settings.action.indexOf("gemini_") === 0 ? "Comprobando Gemini…"
                      : settings.gemini.notice || settings.gemini.mensaje || "Cargando configuración…"
                textFormat: Text.PlainText
                color: settings.gemini.estado === "conectado" ? "#70e0b4" : settings.muted
                wrapMode: Text.Wrap
                font.pixelSize: 16
            }
            Text {
                width: parent.width
                text: "Obtén una clave en Google AI Studio, pégala aquí y pulsa Guardar y probar."
                color: settings.muted
                wrapMode: Text.Wrap
                font.pixelSize: 16
            }
            Button {
                text: "Abrir Google AI Studio"
                onClicked: Qt.openUrlExternally("https://aistudio.google.com/apikey")
            }
            TextField {
                id: geminiKey
                objectName: "geminiKey"
                width: parent.width
                placeholderText: "Pega tu clave de Gemini"
                Accessible.name: "Clave de Gemini"
                echoMode: TextInput.Password
                enabled: settings.idle
                maximumLength: 256
            }
            Row {
                spacing: 8
                Button {
                    objectName: "geminiConnect"
                    text: geminiKey.text ? "Guardar y probar" : "Probar conexión"
                    enabled: settings.idle && (geminiKey.text.trim() !== ""
                             || (!!settings.gemini.origen && settings.gemini.estado !== "no_configurado"))
                    onClicked: {
                        const action = geminiKey.text ? "gemini_save" : "gemini_test"
                        if (settings.backend.configureService(action, geminiKey.text, ""))
                            geminiKey.clear()
                    }
                }
                Button {
                    text: "Desconectar Gemini"
                    enabled: settings.idle && settings.gemini.origen === "local"
                    onClicked: settings.backend.configureService("gemini_disconnect", "", "")
                }
            }
        }
    }
}
