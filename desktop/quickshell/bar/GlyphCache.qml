pragma Singleton
import QtQuick
import Quickshell
import "GlyphMetrics.js" as Metrics

Singleton {
    id: root
    Component {
        id: metricsComponent
        TextMetrics {}
    }

    function measure(family, pixelSize, text) {
        if (!text || !(pixelSize > 0)) return { x: 0, y: 0, width: 0, height: 0 }
        const fam = family || ""
        const px = Math.max(1, Math.round(pixelSize))
        return Metrics.cachedInk(fam, px, text, function () {
            const tm = metricsComponent.createObject(root, {
                text: text,
                font: Qt.font({ family: fam, pixelSize: px * Metrics.METRICS_SCALE })
            })
            if (!tm) return { x: 0, y: 0, width: 0, height: 0 }
            const r = tm.tightBoundingRect
            const entry = { x: r.x, y: r.y, width: r.width, height: r.height }
            tm.destroy()
            return entry
        })
    }
}
