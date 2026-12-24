pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

Singleton {
    id: root

    readonly property string path: Quickshell.env("ONINIX_GREETER_THEME") ?? ""
    readonly property var values: root.parse()
    readonly property bool loaded: values.colors !== undefined

    readonly property color background: values.colors?.background ?? "black"
    readonly property color field: values.colors?.field ?? "black"
    readonly property color text: values.colors?.text ?? "white"
    readonly property color soft: values.colors?.soft ?? "white"
    readonly property color muted: values.colors?.muted ?? "gray"
    readonly property color accent: values.colors?.accent ?? "white"
    readonly property color error: values.colors?.error ?? "white"

    readonly property var metrics: values.metrics ?? ({})
    readonly property string fontFamily: metrics.font_family ?? "sans-serif"
    readonly property string monoFamily: metrics.mono_family ?? "monospace"
    readonly property real clockSize: metrics.clock_size ?? 32
    readonly property real dateSize: metrics.date_size ?? 13
    readonly property real captionSize: metrics.caption_size ?? 12
    readonly property real labelSize: metrics.label_size ?? 13
    readonly property real fieldRadius: metrics.field_radius ?? 4
    readonly property real borderWidth: metrics.border_width ?? 1
    readonly property real fieldWidth: metrics.field_width ?? 360
    readonly property real fieldHeight: metrics.field_height ?? 52

    readonly property var boot: values.boot ?? ({})
    readonly property real emblemSize: boot.emblem_size ?? 0.3
    readonly property real emblemRise: boot.emblem_rise ?? 0.07
    readonly property real captionY: boot.caption_y ?? 0.68
    readonly property real pulseY: boot.pulse_y ?? 0.74
    readonly property string bootFont: boot.font_family ?? "sans-serif"

    function bootPoints(height) {
        if (height >= (boot.large_from ?? 1800)) return boot.font_large ?? 32
        if (height >= (boot.medium_from ?? 1300)) return boot.font_medium ?? 24
        return boot.font_small ?? 16
    }
    function unit(height) { return bootPoints(height) / (boot.font_small ?? 16) }
    function points(value, height) { return Math.round(value * unit(height) * 4 / 3) }

    function parse() {
        if (root.path === "") {
            console.warn("greeter: ONINIX_GREETER_THEME is not set")
            return ({})
        }
        try {
            return JSON.parse(file.text())
        } catch (e) {
            console.warn("greeter: unreadable theme file", root.path, e)
            return ({})
        }
    }

    FileView {
        id: file
        path: root.path
        blockLoading: true
        printErrors: false
    }
}
