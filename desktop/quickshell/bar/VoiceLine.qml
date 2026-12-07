import QtQuick
import "../shared" as Shared

Item {
    id: root
    property real level: 0
    property bool calm: false
    property bool running: true
    property real amp: 0
    property real phase: 0
    readonly property real stroke: Math.max(1, Shared.DesktopStyle.px(3) / 2)
    readonly property var strands: [
        {tone: Colors.accent, alpha: 0.95, waves: 1.6, speed: 1.0, weight: 1.0, shift: 0},
        {tone: Colors.foreground, alpha: 0.7, waves: 2.3, speed: -0.7, weight: 0.7, shift: 1.9},
        {tone: Colors.accent, alpha: 0.45, waves: 1.1, speed: 0.5, weight: 0.85, shift: 3.7},
        {tone: Colors.dim, alpha: 0.6, waves: 2.9, speed: 1.3, weight: 0.45, shift: 5.1}
    ]
    implicitHeight: Shared.DesktopStyle.px(28)
    onStrandsChanged: canvas.requestPaint()
    FrameAnimation {
        running: root.running && root.visible
        onTriggered: {
            const target = root.calm ? 0.12 : Math.max(0.06, Math.pow(Math.min(1, Math.max(0, root.level)), 0.6))
            const settled = Math.abs(target - root.amp) < 0.002
            root.amp += (target - root.amp) * Math.min(1, frameTime * (target > root.amp ? 18 : 6))
            if (Shared.DesktopStyle.motion) root.phase += frameTime * (root.calm ? 2 : 5)
            else if (settled) return
            canvas.requestPaint()
        }
    }
    Canvas {
        id: canvas
        anchors.fill: parent
        onPaint: {
            const ctx = getContext("2d")
            ctx.reset()
            const w = width, h = height, steps = Math.max(24, Math.round(w / 4))
            const reach = Math.max(0, h / 2 - root.stroke)
            ctx.lineWidth = root.stroke
            ctx.lineCap = "round"
            ctx.lineJoin = "round"
            for (const strand of root.strands) {
                const swell = 0.75 + 0.25 * Math.sin(root.phase * 0.6 * strand.speed + strand.shift)
                ctx.strokeStyle = Qt.alpha(strand.tone, strand.alpha)
                ctx.beginPath()
                for (let i = 0; i <= steps; i++) {
                    const x = i / steps, pinch = Math.pow(Math.sin(Math.PI * x), 2)
                    const y = h / 2 + reach * root.amp * strand.weight * swell * pinch
                        * Math.sin(2 * Math.PI * strand.waves * x + root.phase * strand.speed + strand.shift)
                    if (i) ctx.lineTo(x * w, y); else ctx.moveTo(0, y)
                }
                ctx.stroke()
            }
        }
    }
}
