pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Shapes

// Share the chip's ink box and tint. Only these local paths can reach the renderer.
ChipGlyph {
    id: icon
    required property string symbol
    readonly property bool gear: ["gear-heart", "gear-bolt", "gear-shield"].includes(symbol)
    text: gear ? "" : symbol
    Loader {
        active: icon.gear
        anchors.centerIn: parent
        width: icon.paintedSize
        height: width
        sourceComponent: Shape {
            preferredRendererType: Shape.CurveRenderer
            transform: Scale { xScale: icon.paintedSize / 24; yScale: xScale }
            ShapePath {
                strokeColor: "transparent"
                fillColor: icon.color
                fillRule: ShapePath.OddEvenFill
                PathSvg {
                    // Eight teeth with the emblem cut out so it follows any surface.
                    path: "M10 0H14L14.6 2.8L16.6 3.6L19 2L22 5L20.4 7.4L21.2 9.4L24 10V14L21.2 14.6"
                        + "L20.4 16.6L22 19L19 22L16.6 20.4L14.6 21.2L14 24H10L9.4 21.2L7.4 20.4L5 22"
                        + "L2 19L3.6 16.6L2.8 14.6L0 14V10L2.8 9.4L3.6 7.4L2 5L5 2L7.4 3.6L9.4 2.8Z "
                        + (icon.symbol === "gear-heart"
                           ? "M12 18.5L6.4 12.7C2.8 8.6 8.1 4.1 12 8.4C15.9 4.1 21.2 8.6 17.6 12.7Z"
                           : icon.symbol === "gear-bolt" ? "M11 5H16L13 10H18L8.6 20L11 13.5H6Z"
                           : "M12 5.4L18 7.8V11C18 15 15 17.4 12 19C9 17.4 6 15 6 11V7.8Z")
                }
            }
        }
    }
}
