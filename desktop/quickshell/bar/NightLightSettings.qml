pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../shared" as Shared

SettingsGroup {
    id: nightGroup
    component TimeField: TextField {
        Layout.preferredWidth: Shared.DesktopStyle.px(80)
        inputMask: "99:99"
        validator: RegularExpressionValidator { regularExpression: /(?:[01][0-9]|2[0-3]):[0-5][0-9]/ }
        color: Colors.foreground
        background: Rectangle { radius: Shared.DesktopStyle.radiusControl; color: Colors.surface; border.width: Shared.DesktopStyle.stroke; border.color: Colors.outline }
    }
    readonly property var nl: (DesktopData.settings || {}).nightlight || null
    property bool custom: !!nl && nl.from !== ""
    visible: nl !== null
    title: "Night light"
    SettingsRow {
        title: "Night light"
        UiSwitch {
            name: "Night light"
            checked: !!DesktopData.controls.nightlight
            enabled: !DesktopData.busy
            onToggled: DesktopData.act("nightlight")
        }
    }
    SettingsRow {
        title: "Schedule"
        Segmented {
            model: [{id: "sun", title: "Sunset to sunrise"}, {id: "custom", title: "Custom hours"}]
            current: nightGroup.custom ? "custom" : "sun"
            enabled: !DesktopData.busy
            onChosen: id => {
                if (id === "custom") nightGroup.custom = true;
                else { nightGroup.custom = false; DesktopData.act("nightlight-set", [String(nightGroup.nl.kelvin), "", ""]); }
            }
        }
    }
    SettingsRow {
        visible: nightGroup.custom
        title: "Hours"
        UiLabel { text: "From" }
        TimeField { id: nightFrom; text: nightGroup.nl && nightGroup.nl.from ? nightGroup.nl.from : "22:00" }
        UiLabel { text: "to" }
        TimeField { id: nightTo; text: nightGroup.nl && nightGroup.nl.to ? nightGroup.nl.to : "07:00" }
        UiButton {
            text: "Apply"
            enabled: !DesktopData.busy && nightFrom.acceptableInput && nightTo.acceptableInput
            onClicked: DesktopData.act("nightlight-set", [String(nightGroup.nl.kelvin), nightFrom.text, nightTo.text])
        }
    }
    SettingsRow {
        title: "Warmth"
        SettingSlider {
            Layout.preferredWidth: Shared.DesktopStyle.px(300)
            from: 2500; to: 6000; stepSize: 100
            value: nightGroup.nl ? nightGroup.nl.kelvin : 4000
            format: v => Math.round(v) + " K"
            onCommitted: v => DesktopData.act("nightlight-set", [String(Math.round(v)), nightGroup.nl.from, nightGroup.nl.to])
        }
    }
    SettingsRow {
        id: overrideRow
        readonly property bool hasOverride: !!(nightGroup.nl && nightGroup.nl.override)
        title: "Manual warmth"
        subtitle: hasOverride
            ? "Holding " + nightGroup.nl.override + " K until cleared or Night light is turned off."
            : "Hold a warmth now without changing your schedule."
        UiButton {
            text: "3200 K"
            enabled: !DesktopData.busy
            onClicked: DesktopData.act("nightlight-override", ["3200"])
        }
        UiButton {
            text: "4000 K"
            enabled: !DesktopData.busy
            onClicked: DesktopData.act("nightlight-override", ["4000"])
        }
        UiButton {
            visible: overrideRow.hasOverride
            text: "Clear"
            enabled: !DesktopData.busy
            onClicked: DesktopData.act("nightlight-clear")
        }
    }
}
