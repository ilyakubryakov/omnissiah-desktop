from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
GENERATED_PALETTE = ROOT / "shared" / "PaletteDefaults.js"
COMMENTS_AND_STRINGS = re.compile(
    r"""//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|(?<=[(,=:])\s*/(?![/*])(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\n\[])+/[gimsuy]*"""
)
BINDING = re.compile(
    r"(?<![\w.])(?:(?P<color>property\s+color\s+\w+|\w*[Cc]olor|tint|badge|fillStyle|strokeStyle)"
    r"[ \t]*[:=](?!=)|(?P<name>[a-zA-Z_][\w.]*)\s*:)"
)
EXPRESSION_DELIMITER = re.compile(r"[()[\]{},;\n]")
LEADING_OPERATOR = re.compile(r"[?:.+*/%&|<>-]")
TRAILING_OPERATOR = re.compile(r"[?:.+*/%&|<>=-]$")
GEOMETRY = re.compile(r"(?:columns|cols|rows|count|\w+Count|rescaleSize|axis\.[xyz]|angle|rotation|rotationScale|depth|opacity|scale|z)")
GROUP = re.compile(r"(?<![\w.])(axis|border)\s*\{")
PX_CALL = re.compile(r"\bDesktopStyle\.px\s*\(")
PARENTHESIS = re.compile(r"[()]")
SIZE_LITERAL = re.compile(r"(?<![\w.])(?:\d+(?:\.\d+)?|\.\d+)(?![\w.])")
PALETTE_ROLE = re.compile(r"\b(Palette|Colors)\s*\.\s*(\w+)")
PROPERTY = re.compile(r"\bproperty\s+\w+\s+(\w+)\s*:")
NAMED_COLOR = re.compile(r"""(?:^|[?:]|\|\||\?\?|&&)\s*\(*\s*(["'])([a-zA-Z]+)\1(?=\s*\)*\s*(?:$|[:,]|\|\||\?\?))""")
HEX_COLOR = re.compile(r"""(["'])#(?:[a-fA-F0-9]{3}|[a-fA-F0-9]{6}|[a-fA-F0-9]{8})\1""")
CHANNEL = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)"
COLOR_CHANNELS = re.compile(rf"Qt\.(?:rgba|hsla|hsva)\(\s*(?:{CHANNEL}\s*,\s*){{3}}")
ROLE_FILES = {"Palette": ROOT / "shared" / "Palette.qml", "Colors": ROOT / "bar" / "Colors.qml"}
ROLE_FUNCTION = re.compile(r"^\s*function\s+(\w+)\(", re.MULTILINE)
ROLES = {name: set(PROPERTY.findall(path.read_text())) | set(ROLE_FUNCTION.findall(path.read_text()))
         for name, path in ROLE_FILES.items()}
FONT_ERROR = "use a DesktopStyle token for pixelSize"

def mask(source, *, strings=False):
    def replace(match):
        text = match[0]
        if text.startswith(("//", "/*")):
            return re.sub(r"[^\n]", " ", text)
        return re.sub(r"[^\n]", "@", text) if strings else text

    return COMMENTS_AND_STRINGS.sub(replace, source)

def expression_end(code, start, *, group=False):
    depth = 0
    for token in EXPRESSION_DELIMITER.finditer(code, start):
        char = token[0]
        if char in "([{":
            depth += 1
        elif char in ")]}":
            if depth == 0:
                return token.start()
            depth -= 1
            if depth == 0 and group:
                return token.end()
        elif depth == 0:
            if char == "\n":
                before = code[start:token.start()].rstrip()
                after = code[token.end():].lstrip()
                if not before or LEADING_OPERATOR.match(after) or TRAILING_OPERATOR.search(before):
                    continue
            return token.start()
    return len(code)

def px_calls(expression):
    cursor = 0
    while call := PX_CALL.search(expression, cursor):
        depth = 1
        for paren in PARENTHESIS.finditer(expression, call.end()):
            depth += 1 if paren[0] == "(" else -1
            if depth == 0:
                cursor = paren.end()
                yield call.start(), cursor, expression[call.end():paren.start()]
                break
        else:
            return

def token_violations(source, *, fixed_font=False):
    raw = mask(source)
    code = mask(raw, strings=True)
    for role in PALETTE_ROLE.finditer(code):
        singleton, name = role.groups()
        if name not in ROLES[singleton]:
            yield role.start(), f"unknown role {singleton}.{name}"

    groups = [
        (group[1], group.end(), expression_end(code, group.end() - 1, group=True))
        for group in GROUP.finditer(code)
    ]
    for binding in BINDING.finditer(code):
        name = binding["name"]
        if name in {"width", "x", "y", "z"}:
            for group, start, end in groups:
                if start <= binding.start() < end:
                    name = f"{group}.{name}"
                    break
        if binding["color"] or name in {"font.pixelSize", "pixelSize", "border.width"} or (name and GEOMETRY.fullmatch(name)):
            start = binding.end()
            end = expression_end(code, start)
            value = code[start:end]
            calls = list(px_calls(value))
            if name in {"font.pixelSize", "pixelSize"} and not fixed_font:
                for begin, finish, _ in reversed(calls):
                    value = value[:begin] + "token" + value[finish:]
                if SIZE_LITERAL.search(value):
                    yield binding.start(), FONT_ERROR
            elif name == "border.width" and any(re.fullmatch(r"\s*1(?:\.0+)?\s*", arg) for _, _, arg in calls):
                yield binding.start(), "keep 1 px borders independent of font size"
            elif name and GEOMETRY.fullmatch(name) and calls:
                yield binding.start(), f"keep {name} independent of font size"
            elif binding["color"] and any(match[2].lower() != "transparent" for match in NAMED_COLOR.finditer(raw[start:end])):
                yield binding.start(), "use a Palette role for named colors"
    for literal in (*HEX_COLOR.finditer(raw), *COLOR_CHANNELS.finditer(code)):
        yield literal.start(), "use a Palette role for RGB colors"

BAR_SURFACES = sorted(path for folder in ("bar", "shared") for path in (ROOT / folder).iterdir()
                      if path.suffix in {".qml", ".js"}) + [ROOT / "CheatPanel.qml"]
STYLE = (ROOT / "shared" / "DesktopStyle.qml").read_text()
FONT_ROLE_SIZES = {10, 11, 12, 13, 15, 16, 20, 24, 32}
DISPLAY_FONT_MIN = 26
BRAND_GLYPHS = {0xF313, 0xEC81, 0xEC82, 0xEF94, 0xE632}
RADIUS_BINDING = re.compile(r"(?<![\w.])radius\s*:")
FONT_BINDING = re.compile(r"(?<![\w])(?:font\.)?pixelSize\s*:")
ESCAPED_GLYPH = re.compile(r"\\u(?:\{([0-9a-fA-F]+)\}|([0-9a-fA-F]{4}))")
NUMBER = re.compile(r"(?<![\w.])\d+(?:\.\d+)?(?![\w.])")
HALF = re.compile(r"/\s*2\b|Math\.max\(\s*0\s*,|^\s*0\s*$|[?:]\s*0\s*$|\bwidth \* 0\.\d+")
LEGACY_STYLE = set("""
""".split())
WINDOW_RADII = {"radiusSmall", "radiusControl", "radiusCard", "radiusWindow", "radiusBadge",
                "radiusCombo", "radiusRow", "radiusMenu"}
PANEL_RADII = {"radiusPanel", "radiusPanelControl", "radiusPanelSurface"}
PANEL_SURFACES = {
    "bar/Seg.qml": set(), "bar/StatusChip.qml": set(), "bar/BarWorkspaces.qml": set(),
    "bar/BarItems.qml": set(), "bar/AppButton.qml": set(), "bar/SpectrumBars.qml": set(),
    "bar/OmarchyTopBar.qml": set(), "bar/StationDock.qml": {"radiusControl"},
}
RADIUS_TOKEN = re.compile(r"\bDesktopStyle\.(radius\w+)")
RAW_RADIUS_METRIC = re.compile(r"\bmetrics\.(?:\w*radius\w*)")

def radius_split_violations(name, source):
    code = mask(source, strings=True)
    panel = PANEL_SURFACES.get(name)
    for token in RADIUS_TOKEN.finditer(code):
        used = token[1]
        if used not in WINDOW_RADII | PANEL_RADII:
            yield f"{name}: unknown radius token {used}"
        elif used in PANEL_RADII and panel is None:
            yield f"{name}: {used} is for panel surfaces; a window uses a window radius"
        elif used in WINDOW_RADII and panel is not None and used not in panel:
            yield f"{name}: {used} is always soft; a panel surface uses radiusPanel*"
    if name != "shared/DesktopStyle.qml" and RAW_RADIUS_METRIC.search(code):
        yield f"{name}: read radii through DesktopStyle tokens, not metrics"

def private_use(code):
    return 0xE000 <= code <= 0xF8FF

def style_violations(source):
    code = mask(mask(source), strings=True)
    for binding in RADIUS_BINDING.finditer(code):
        value = code[binding.end():expression_end(code, binding.end())]
        if PX_CALL.search(value) or NUMBER.search(HALF.sub("", value)):
            yield binding.start(), "radius: use a DesktopStyle radius token (or width / 2 for a circle)"
    for binding in FONT_BINDING.finditer(code):
        value = code[binding.end():expression_end(code, binding.end())]
        for _, _, argument in px_calls(value):
            for number in NUMBER.findall(argument):
                size = float(number)
                if size not in FONT_ROLE_SIZES and size < DISPLAY_FONT_MIN:
                    yield binding.start(), f"font size px({number}) is not a text role or icon size"
    raw = mask(source)
    for escape in ESCAPED_GLYPH.finditer(raw):
        point = int(escape[1] or escape[2], 16)
        if private_use(point) and point not in BRAND_GLYPHS:
            yield escape.start(), f"glyph U+{point:04X} is not a Material Design Icon (U+F0001 and up)"
    for offset, char in enumerate(raw):
        if private_use(ord(char)) and ord(char) not in BRAND_GLYPHS:
            yield offset, f"glyph U+{ord(char):04X} is not a Material Design Icon (U+F0001 and up)"

def file_style_violations(path):
    source = path.read_text()
    return [f"{path.relative_to(ROOT)}:{source.count(chr(10), 0, offset) + 1}: {message}"
            for offset, message in style_violations(source)]

class DesignTokensTest(unittest.TestCase):
    def test_quickshell_uses_design_tokens(self):
        violations = []
        for path in sorted(ROOT.rglob("*")):
            if path.suffix not in {".qml", ".js"} or path == GENERATED_PALETTE:
                continue
            source = path.read_text()
            for offset, message in token_violations(source, fixed_font=False):
                line = source.count("\n", 0, offset) + 1
                violations.append(f"{path.relative_to(ROOT)}:{line}: {message}")
        self.assertEqual(violations, [])

    def test_panel_geometry_uses_logical_pixels(self):
        code = mask((ROOT / "bar" / "PanelStyle.qml").read_text(), strings=True)
        for name in ("barHeight", "widthPercent", "cornerRadius"):
            binding = re.search(rf"\b{name}\s*:", code)
            value = code[binding.end():expression_end(code, binding.end())]
            self.assertNotRegex(value, r"\bDesktopStyle\.(?!comfortable\b)\w+")
        side_gap = re.search(r"\bfunction sideGapFor\([^)]*\)\s*(\{)", code)
        start = side_gap.start(1)
        self.assertNotIn("DesktopStyle.", code[start:expression_end(code, start, group=True)])

    def test_detects_literal_values_in_bindings(self):
        for binding in (
            "font.pixelSize: 12", "font { pixelSize: 12 }",
            "font.pixelSize: compact ? 12 : Shared.DesktopStyle.fontSize",
            "font.pixelSize: Colors.fontSize + 2",
            "font.pixelSize: Math.max(\n    12, Colors.fontSize)",
            'color: "red"', '{ color: "orchid", value: 42 }', "color: pending\n    ? Palette.accent\n    : 'DarkGoldenRod'",
            'border.color: "#b8473a"', "color: Qt.rgba(1, 0, 0, alpha)",
        ):
            with self.subTest(binding=binding):
                self.assertTrue(list(token_violations(binding)))

    def test_detects_unknown_roles_and_scaled_geometry(self):
        for binding, message in (
            ("color: Palette.noSuchRole", "unknown role Palette.noSuchRole"),
            ("color: Bar.Colors.noSuchRole", "unknown role Colors.noSuchRole"),
            ("columns: Shared.DesktopStyle.px(7)", "keep columns"),
            ("rows: active\n ? 1\n : DesktopStyle.px(3)", "keep rows"),
            ("readonly property int count: Math.max(1,\n    DesktopStyle.px(12))", "keep count"),
            ("columnCount: wide ? DesktopStyle.px(3) : 2", "keep columnCount"),
            ("axis { x: DesktopStyle.px(1); y: 0 }", "keep axis.x"),
            ("rescaleSize: DesktopStyle.px(64)", "keep rescaleSize"),
            ("border.width: DesktopStyle.px(1)", "keep 1 px borders"),
            ("border { color: Palette.accent; width: DesktopStyle.px(\n 1.0) }", "keep 1 px borders"),
        ):
            with self.subTest(binding=binding):
                self.assertTrue(any(message in error for _, error in token_violations(binding)))

    def test_accepts_tokens_transparency_and_non_color_strings(self):
        code = """
            font.pixelSize: Shared.DesktopStyle.px(compact ? 12 : 15)
            font.pixelSize: Math.max(Bar.Colors.fontSize, Shared.DesktopStyle.px(Math.max(11, 12)))
            color: level === "red" ? Palette.statusUrgent : "transparent"
            color: Qt.rgba(Palette.accent.r, Palette.accent.g, Palette.accent.b, 0.3)
            text: "Palette.noSuchRole; columns: DesktopStyle.px(7)"
            targetCellWidth: DesktopStyle.px(240)
            columns: Math.max(1, Math.floor(width / targetCellWidth))
            border.width: focused ? DesktopStyle.px(2) : 1
            axis { x: 0; y: 1 }
        """
        self.assertEqual(list(token_violations(code)), [])

    def test_design_tokens_exist(self):
        for token in ("gapHair", "space1", "space2", "space3", "space4", "space6", "space8",
                      *sorted(WINDOW_RADII | PANEL_RADII), "controlHeightSmall", "tileHeight", "rowHeight",
                      "iconSmall", "iconMedium", "iconLarge", "iconHero", "stroke", "disabledOpacity",
                      "textMicro", "textCaption", "textSmall", "textLabel", "textTitle", "textHeadline",
                      "cardNarrow", "cardDefault", "cardWide"):
            with self.subTest(token=token):
                self.assertRegex(STYLE, rf"readonly property (?:int|real) {token}:")
        for role in ("surface", "surfaceRaised", "outline", "windowOutline", "stateHover", "statePressed", "stateOn",
                     "onText", "controlFill", "onAccent"):
            with self.subTest(role=role):
                self.assertIn(role, ROLES["Colors"])

    def test_window_radii_are_always_soft_and_panel_radii_follow_the_setting(self):
        self.assertIn("readonly property var radii: Radius.radii(liveMetrics, preferences, MetricDefaults.values)\n", STYLE)
        for token, source in (("radiusSmall", "radii.soft_small"), ("radiusControl", "radii.soft_control"),
                              ("radiusCard", "radii.soft_card"), ("radiusWindow", "radii.soft_panel"),
                              ("radiusBadge", "Math.min(radiusSmall, px(6))"),
                              ("radiusCombo", "unified ? radiusControl : metrics.combo_radius"),
                              ("radiusRow", "unified ? radiusSmall : metrics.row_radius"),
                              ("radiusMenu", "unified ? radiusCard : metrics.popup_radius"),
                              ("radiusPanel", "Math.min(radii.panel_small, px(6))"),
                              ("radiusPanelControl", "radii.panel_control"),
                              ("radiusPanelSurface", "radii.panel_panel")):
            with self.subTest(token=token):
                self.assertIn(f"readonly property int {token}: {source}\n", STYLE)
        self.assertNotIn("radiusChip", STYLE)
        defaults = (ROOT / "shared" / "UiMetricsDefaults.js").read_text()
        for name in ("small", "control", "card", "panel"):
            self.assertRegex(defaults, rf'"soft_radius_{name}": [1-9]')
            self.assertRegex(defaults, rf'"panel_radius_{name}": 0\b')

    def test_radius_tokens_stay_on_their_side_of_the_split(self):
        violations = []
        for path in BAR_SURFACES:
            name = path.relative_to(ROOT).as_posix()
            violations += radius_split_violations(name, path.read_text())
        self.assertEqual(violations, [])
        for name in PANEL_SURFACES:
            self.assertTrue((ROOT / name).is_file(), name)
        for name in ("bar/BarPopup.qml", "bar/ToolOverlay.qml", "bar/DesktopPanel.qml", "bar/MonthCalendar.qml",
                     "CheatPanel.qml"):
            source = (ROOT / name).read_text()
            self.assertIn("DesktopStyle.radiusWindow", source, name)
            self.assertIn("Colors.windowOutline", source, name)
        for name in ("bar/NotificationDrawer.qml", "bar/DesktopMenu.qml", "bar/Dropdown.qml", "bar/AudioOsd.qml", "bar/DictationOsd.qml"):
            source = (ROOT / name).read_text()
            self.assertIn("DesktopStyle.radiusCard", source, name)
            self.assertIn("Colors.windowOutline", source, name)
        self.assertNotRegex(mask((ROOT / "bar" / "BarPopup.qml").read_text()), r"Behavior on margins")

    def test_radius_split_lint_detects_and_accepts(self):
        for name, line, message in (
            ("bar/Tile.qml", "radius: Shared.DesktopStyle.radiusPanel", "panel surfaces"),
            ("bar/Seg.qml", "radius: Shared.DesktopStyle.radiusControl", "always soft"),
            ("bar/StationDock.qml", "radius: Shared.DesktopStyle.radiusCard", "always soft"),
            ("bar/Tile.qml", "radius: Shared.DesktopStyle.radiusChip", "unknown radius token"),
            ("bar/UiComboBox.qml", "radius: Shared.DesktopStyle.metrics.combo_radius", "not metrics"),
            ("bar/Tile.qml", "radius: Shared.DesktopStyle.metrics.radius_card", "not metrics"),
        ):
            with self.subTest(line=line):
                self.assertTrue(any(message in error for error in radius_split_violations(name, line)), line)
        for name, line in (
            ("bar/Tile.qml", "radius: Shared.DesktopStyle.radiusCard"),
            ("bar/Seg.qml", "radius: Shared.DesktopStyle.radiusPanel"),
            ("bar/StationDock.qml", "radius: Math.min(Shared.DesktopStyle.radiusPanelSurface, height / 2)"),
            ("bar/StationDock.qml", "radius: Shared.DesktopStyle.radiusControl"),
            ("bar/Tile.qml", "// radius: Shared.DesktopStyle.radiusPanel"),
        ):
            with self.subTest(line=line):
                self.assertEqual(list(radius_split_violations(name, line)), [])

    def test_doctor_and_tools_chips_do_not_share_a_glyph(self):
        doctor = (ROOT / "bar" / "BarSystem.qml").read_text()
        spirits = re.search(r"readonly property string doctorGlyph: (.+)", doctor)[1]
        glyphs = {int(code, 16) for code in re.findall(r"\\u\{([0-9A-F]+)\}", spirits)}
        self.assertEqual(len(glyphs), 4)
        self.assertFalse(glyphs & {0xF1064, 0xF1322}, "Doctor must not look like the Tools chip")
        self.assertIn(0xF04D9, glyphs)

    def test_panels_use_one_radius_set_one_icon_family_and_the_text_roles(self):
        violations = []
        for path in BAR_SURFACES:
            if path.relative_to(ROOT).as_posix() not in LEGACY_STYLE:
                violations += file_style_violations(path)
        self.assertEqual(violations, [])

    def test_legacy_list_only_shrinks(self):
        known = {path.relative_to(ROOT).as_posix() for path in BAR_SURFACES}
        self.assertEqual(sorted(LEGACY_STYLE - known), [])
        clean = [name for name in sorted(LEGACY_STYLE) if not file_style_violations(ROOT / name)]
        self.assertEqual(clean, [], "these files are migrated: remove them from LEGACY_STYLE")

    def test_style_lint_detects_and_accepts(self):
        for binding, message in (
            ("radius: Shared.DesktopStyle.px(20)", "radius"),
            ("radius: 6", "radius"),
            ("radius: Math.min(Shared.DesktopStyle.px(6), height / 3)", "radius"),
            ("font.pixelSize: Shared.DesktopStyle.px(14)", "px(14)"),
            ("font.pixelSize: Shared.DesktopStyle.px(compact ? 12 : 19)", "px(19)"),
            ('glyph: "\\uf044"', "U+F044"),
            ('glyph: "\\u{F1DE}"', "U+F1DE"),
            ('glyph: "\uf023"', "U+F023"),
        ):
            with self.subTest(binding=binding):
                self.assertTrue(any(message in error for _, error in style_violations(binding)), binding)
        accepted = """
            radius: Shared.DesktopStyle.radiusCard
            radius: Math.max(0, parent.radius - root.inset)
            radius: Math.min(height / 2, Shared.DesktopStyle.radiusControl)
            radius: width / 2
            radius: 0
            radius: preview ? Shared.DesktopStyle.radiusBadge : 0
            radius: Math.round(width * 0.27)
            font.pixelSize: Shared.DesktopStyle.textLabel
            font.pixelSize: Shared.DesktopStyle.px(compact ? 12 : 13)
            font.pixelSize: Shared.DesktopStyle.px(42)
            glyph: "\\u{F1064}"
            glyph: "\\uf313"
            glyph: "\\u{EC82}"
            text: e.command.map(a => "'" + a.replace(/'/g, "'\\\\''") + "'").join(" ")
            radius: Shared.DesktopStyle.radiusCard
            text: "caf\\u00e9 \\u2026"
        """
        self.assertEqual(list(style_violations(accepted)), [])

    def test_switch_focus_ring_is_outside_the_fill(self):
        switch = (ROOT / "bar" / "UiSwitch.qml").read_text()
        self.assertRegex(switch, r"visible: root\.activeFocus\n\s+anchors\.fill: parent; anchors\.margins: -\(root\.inset \+ border\.width\)")
        self.assertRegex(switch, r"border\.width: Math\.max\(2, Shared\.DesktopStyle\.focusWidth\); border\.color: Colors\.foreground")
        self.assertNotRegex(switch, r"border\.color: activeFocus \? Colors\.accent")

    def test_pinned_tool_popups_take_the_keyboard_and_previews_never_do(self):
        popup = (ROOT / "bar" / "BarPopup.qml").read_text()
        self.assertIn("WlrLayershell.keyboardFocus: pinned && focusOnPin ? WlrKeyboardFocus.OnDemand : WlrKeyboardFocus.None", popup)
        self.assertIn("Keys.onEscapePressed: root.dismiss()", popup)
        for name in ("BarWindow.qml", "OmarchyTopBar.qml"):
            source = (ROOT / "bar" / name).read_text()
            self.assertIn("toolsPopup.togglePinned()", source)
            self.assertNotIn("focusOnPin: false", source, name)
