import QtQuick
import "../shared" as Shared
import "GlyphMetrics.js" as Metrics

Item {
    id: icon
    property alias text: glyph.text
    property alias color: glyph.color
    property real size: Shared.DesktopStyle.iconSmall
    property real paintedSize: size
    readonly property int renderedFontSize: Math.max(1, Math.round(size))
    readonly property real glyphImplicitWidth: glyph.implicitWidth
    readonly property real glyphImplicitHeight: glyph.implicitHeight
    readonly property var inkRect: glyph.text !== ""
        ? GlyphCache.measure(Colors.iconFont, renderedFontSize, glyph.text)
        : ({ x: 0, y: 0, width: 0, height: 0 })
    readonly property var fit: Metrics.fitGlyph(
        inkRect, Metrics.METRICS_SCALE, width, height, paintedSize, glyph.baselineOffset
    )
    implicitWidth: Math.ceil(size * 1.2)
    implicitHeight: Math.ceil(size * 1.2)

    Text {
        id: glyph
        textFormat: Text.PlainText
        x: icon.fit.hasInk ? icon.fit.x : Math.round((icon.width - implicitWidth) / 2)
        y: icon.fit.hasInk ? icon.fit.y : Math.round((icon.height - implicitHeight) / 2)
        color: Colors.foreground
        font.family: Colors.iconFont
        font.pixelSize: icon.renderedFontSize
        transformOrigin: Item.TopLeft
        scale: icon.fit.scale
        renderType: icon.paintedSize > 0 ? Text.QtRendering : Text.NativeRendering
    }
}
