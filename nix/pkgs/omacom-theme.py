from pathlib import Path
import re
header = Path('src/theme.h')
if header.exists():
    s = header.read_text().replace('#include <QObject>', '#include <QObject>\n#include <QVariantMap>')
    s = s.replace('    Q_OBJECT', '    Q_OBJECT\n    Q_PROPERTY(QVariantMap palette READ palette NOTIFY changed)')
    s = s.replace('public:', 'public:\n    QVariantMap palette() const;', 1)
    header.write_text(s)
    cpp = Path('src/theme.cpp')
    s = cpp.read_text()
    s += '''
QVariantMap Theme::palette() const {
    QVariantMap values;
    QFile file(m_directory + "/current/omacom-colors.toml");
    if (file.open(QIODevice::ReadOnly)) {
        const QRegularExpression entry(R"re(^\\s*([a-z_]+)\\s*=\\s*"(#[0-9a-fA-F]{6})")re");
        while (!file.atEnd()) {
            const auto match = entry.match(QString::fromUtf8(file.readLine()));
            if (match.hasMatch()) values[match.captured(1)] = match.captured(2);
        }
    }
    values["light"] = QColor(values.value("background").toString()).lightness() > 128;
    return values;
}
'''
    if '#include <QColor>' not in s:s = '#include <QColor>\n' + s
    s = s.replace('void Theme::reload() {', 'void Theme::reload() {\n    QMetaObject::invokeMethod(this, [this] { emit changed(); }, Qt::QueuedConnection);')
    cpp.write_text(s)
    roles = {
        '#0e0e10':'background', '#161618':'dark_background', '#1c1c1e':'lighter_background',
        '#2c2c2f':'lighter_background', '#3a3a3c':'selection', '#b8b8bc':'muted',
        '#8e8e93':'muted', '#d6d6da':'foreground', '#7a7a80':'muted', '#5a5a60':'muted',
        '#eeeef0':'foreground', '#8d8d96':'muted', '#5c5c64':'muted', '#f0605c':'red',
        '#1f1f23':'selection', '#3a3a3e':'selection', '#202023':'lighter_background',
        '#39393e':'selection', '#ffffff':'foreground', '#2a2a2e':'selection',
    }
    for qml in Path('src').rglob('*.qml'):
        s = qml.read_text()
        for literal, role in roles.items():s = re.sub('"'+literal+'"', 'theme.palette.'+role, s, flags=re.I)
        s = s.replace('Material.theme: Material.Dark', 'Material.theme: theme.palette.light ? Material.Light : Material.Dark')
        qml.write_text(s)
