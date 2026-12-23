.pragma library
var groups = ["network", "hardware", "personal", "work", "system"]
var pages = [
    {id:"network", group:"network", tone:"blue", title:"Connections", glyph:"\u{F059F}", keywords:"wifi lan bluetooth сеть интернет впн"},
    {id:"audio", group:"hardware", tone:"magenta", title:"Sound", glyph:"\u{F057E}", keywords:"volume microphone output headphones звук громкость микрофон наушники"},
    {id:"displays", group:"hardware", tone:"magenta", title:"Displays", glyph:"\u{F0379}", keywords:"monitor scale hdr color profile saturation gamut edid oled resolution экран монитор масштаб разрешение цвета насыщенность профиль"},
    {id:"devices", group:"hardware", tone:"magenta", title:"Devices", glyph:"\u{F030C}", keywords:"keyboard layout mouse touchpad trackpad gestures swipe sensitivity scroll printer devices клавиатура раскладка мышь тачпад жесты свайп чувствительность прокрутка принтер"},
    {id:"power", group:"hardware", tone:"magenta", title:"Power", glyph:"\u{F0425}", keywords:"sleep idle lock screen timeout battery сон экран автоблокировка засыпание питание"},
    {id:"themes", group:"personal", tone:"cyan", title:"Themes & wallpapers", glyph:"\u{F03D8}", keywords:"theme wallpaper colors light dark тема обои цвет светлая темная"},
    {id:"widgetLibrary", group:"personal", tone:"cyan", title:"Widget library", glyph:"\u{F072C}", keywords:"widget library custom desktop editor create ai claude local prompt metric threshold alert temperature trend виджеты виджет библиотека создать редактор рабочий стол нейросеть порог температура оповещение"},
    {id:"panels", group:"personal", tone:"cyan", title:"Panels & windows", glyph:"\u{F056E}", keywords:"gap gaps tiling panel rounding radius width height opacity appearance font metrics geometry spacing unit density focus ring native unified dock omarchy style blur glass border effects magnify beos haiku deskbar replicants expando submenu bevel flat titlebar tab plasma kde breeze kickoff task manager tray peek гап отступ панели скругление длина высота прозрачность шрифт метрики геометрия радиус плотность док омарчи стиль лупа стекло эффекты дескбар беос хайку репликанты вкладка плазма кде бриз кикофф панель задач трей"},
    {id:"apps", group:"personal", tone:"cyan", title:"Apps & icons", glyph:"\u{F003B}", keywords:"icons launchers pin applications tint monochrome duotone значки иконки приложения закрепить тон монохром дуотон"},
    {id:"notifications", group:"personal", tone:"cyan", title:"Notifications", glyph:"\u{F009A}", keywords:"notifications popups toasts alerts delivery rules tier important quiet hidden ignored do not disturb уведомления всплывающие оповещения правила доставка тихие важные скрытые"},
    {id:"modes", group:"work", tone:"yellow", title:"Work modes", glyph:"\u{F00D6}", keywords:"call meeting music record game focus режим звонок запись встреча работа"},
    {id:"calendars", group:"work", tone:"yellow", title:"Calendars", glyph:"\u{F00ED}", keywords:"google microsoft office calendar meeting календарь встречи аккаунт"},
    {id:"session", group:"work", tone:"yellow", title:"Session", glyph:"\u{F04C5}", keywords:"shortcuts capture recording autostart горячие клавиши запись автозапуск"},
    {id:"agents", group:"work", tone:"yellow", title:"Agents", glyph:"\u{F06A9}", keywords:"antigravity agy claude codex accounts sign in login budget default local models machine spirit"},
    {id:"system", group:"system", tone:"green", title:"System", glyph:"\u{F01C5}", keywords:"backup update services generation system бэкап резервные обновления службы"},
    {id:"guide", group:"system", tone:"green", title:"Shortcuts & guide", glyph:"\u{F02D7}", keywords:"help cheatsheet manual hotkeys keyboard shortcuts помощь шпаргалка сочетания клавиши подсказки инструкция"}
]
var items = {
    widgetLibrary: [["New widget", "create custom widget ai generate prompt desktop metric threshold создать виджет генерация порог"],
                    ["Built-in widgets", "edit rename icon изменить переименовать значок встроенные виджеты"],
                    ["System updates", "widget обновления системы виджет обновлений"],
                    ["Machine Spirit", "widget doctor system health доктор здоровье системы"]],
    audio: [["Output", "volume speakers headphones громкость наушники колонки"], ["Microphone", "mic voice dictation speech assistant audio input gain голос голосовой голосом диктовка речь распознавание микрофон вход"],
            ["Noise cancelling", "rnnoise denoise microphone calls шумоподавление микрофон звонок"],
            ["System sounds", "event notification beeps системные звуки уведомления"],
            ["Applications", "app volume streams приложения потоки"]],
    network: [["Wi-Fi", "wireless wlan вайфай беспроводная"], ["Wired", "ethernet lan кабель проводная"],
              ["VPN", "wireguard openvpn vpn import импортировать"], ["Bluetooth", "pair headset блютуз"], ["DNS provider", "dns cloudflare google dhcp resolver днс"],
              ["Advanced network settings", "nm nmtui сеть"]],
    displays: [["Quick layouts", "external display laptop extend"], ["Saved display profiles", "save profile monitor audio"], ["Color profile", "saturation edid hdr"],
               ["Arrangement", "position layout monitors расположение мониторы"], ["Reset to defaults", "reset сброс"],
               ["Night light", "warm blue light schedule warmth ночной свет расписание"]],
    devices: [["Phone & tablet", "kde connect kdeconnect android smartphone mobile pairing ping send files clipboard sftp телефон телефона телефоне планшет планшета андроид смартфон обмен передача файлы файлов открыть просмотр папки"], ["Keyboard", "layout repeat раскладка клавиатура"], ["Mouse", "pointer speed мышь скорость"],
              ["Touchpad", "tap scroll sensitivity speed acceleration clickfinger palm тачпад чувствительность скорость ускорение прокрутка"],
              ["Touchpad gestures", "swipe three fingers expose launchpad workspace жесты свайп три пальца воркспейс"],
              ["Scroll speed", "touchpad scroll speed скорость прокрутки тачпад"],
              ["Natural scrolling", "scroll direction прокрутка"], ["Printers", "print принтер печать"], ["Scanners", "scan сканер"]],
    power: [["Lock and sleep", "lock suspend блокировка сон"], ["Screen off", "dpms display off экран выключить"],
            ["Keep awake", "caffeine inhibit не засыпать"], ["Battery", "charge health cycles батарея заряд здоровье"],
            ["When plugged in", "ac profile charging"], ["Default profile on battery", "battery policy power saver"],
            ["Wi-Fi power save", "wifi power battery"], ["Keyboard backlight", "brightness laptop"],
            ["Disable window blur on battery", "power saving battery effects"], ["Charge to only 80%", "charge limit 80 top up лимит зарядки"], ["Brightness", "яркость"]],
    themes: [["Palette", "theme colors palette delete remove local saved тема темы тему удалить удаление локальную цвета палитра палитру"],
             ["Palette Studio", "aether wallpaper colors mood soft vivid muted extract lock contrast blur save apply local theme export favorite toml сохранить применить локальная тема генерация палитра цвета обоев закрепить контраст экспорт избранное"],
             ["Telegram", "telegram chat theme palette loadcolors телеграм цвета палитра"],
             ["Slack", "slack chat theme custom colors import слак цвета палитра"],
             ["Schedule", "light dark schedule sun day night светлая темная расписание"],
             ["Wallpaper", "wallpaper background обои фон"], ["Dim & blur behind windows", "dim blur wallpaper windows затемнение размытие обои окна"],
             ["Open wallpaper gallery", "gallery picker галерея"],
             ["Generate wallpaper", "prompt palette codex references background генерация обоев палитра"],
             ["Saved looks", "preset look сохраненный вид пресет"]],
    panels: [["Desktop style", "classic omarchy dock lagoon island остров лагуна beos haiku plasma breeze layout стиль док омарчи беос хайку плазма бриз"],
             ["Island", "lagoon face alignment shape notch pill width controls остров вырез ширина"],
             ["Panel mode", "laptop desktop auto compact screen mode hub режим ноутбук десктоп авто панель хаб"],
             ["Panel widgets", "status top bar telemetry reorder drag group icon hide keep visible pin compact expanded overflow more виджеты панели виджет панель порядок перетаскивание группа значок скрыть закрепить"],
             ["Widget gallery", "desktop widgets cards lagoon position layout виджеты рабочего стола галерея карточки рабочий стол"],
             ["Terminal opacity", "kitty terminal transparency opacity blur терминал прозрачность размытие блюр"],
             ["Terminal blur", "kitty terminal blur frosted glass on off терминал размытие блюр стекло"],
             ["Compositor blur strength", "hyprland blur strength soft glass strong размытие блюр сила стекло"],
             ["Deskbar", "beos haiku deskbar sidebar bevel flat expando submenu mini edge дескбар беос хайку"],
             ["Deskbar replicants", "beos haiku replicants workspaces pulse ai quotas media meeting care weather shelf репликанты виджеты беос хайку"],
             ["Window tab double-click", "beos haiku window tab titlebar minimize zoom middle click вкладка окна заголовок хайку"],
             ["Plasma panel", "plasma kde breeze floating defloat dodge autohide opacity edge плазма кде бриз панель"],
             ["Application launcher", "plasma kickoff launchpad menu launcher меню приложений кикофф лаунчпад плазма"],
             ["Task Manager style", "plasma breeze task manager icons text grouping панель задач плазма иконки"],
             ["Inline System Tray", "plasma system tray icons attention expander системный трей плазма значки"],
             ["Peek at Desktop button", "plasma show desktop peek button показать рабочий стол плазма кнопка"],
             ["Dock visibility", "dock intellihide smart hide autohide док скрытие"],
             ["Window grouping", "dock grouping split windows per window terminals agents док группировка окна терминалы агенты"],
             ["Position", "dock edge position bottom left right vertical док положение слева справа внизу", "Dock position"],
             ["Dock icons", "dock magnify size color monochrome док иконки лупа"],
             ["Top bar style", "floating glass bar telemetry верхняя панель стекло"],
             ["Compositor effects", "hyprland omarchy haiku breeze blur gradient border squircle spring эффекты размытие рамка анимации хайку бриз"],
             ["UI font", "font typeface шрифт"], ["UI metrics", "radius rounding geometry spacing радиус скругление геометрия"],
             ["Panel size", "height length высота длина"], ["Panel opacity", "transparency opacity прозрачность"],
             ["Rounded corners", "corner radius скругление углы"], ["Panel shape", "islands floating flat острова"],
             ["Windows & motion", "animation анимация окна"],
             ["Panel corners", "square soft rounded bar chips dock углы панели квадратные скругление"],
             ["App window corners", "square soft rounded shadow hyprland rounding углы окна приложений скругление тень"], ["Between tiled windows", "gaps гапы отступы"],
             ["Desktop cards", "widgets desktop виджеты карточки рабочий стол"],
             ["Show Today card", "agenda calendar desktop widget"], ["Show agent office", "agents bridge command office desktop widget"], ["Show music visualizer", "spectrum pinned desktop"]],
    notifications: [["Do not disturb", "dnd mute silence quiet hours не беспокоить тишина"],
                    ["Delivery rules", "tier important quiet hidden rule правила доставка важные тихие скрытые"],
                    ["Often ignored", "suggestions never opened make quiet игнорируемые предложения"],
                    ["Popup position", "notification placement corner top bottom left right center уведомления положение угол сверху снизу слева справа"],
                    ["Display", "notification screen monitor output main focused уведомления экран монитор дисплей", "Notification display"],
                    ["Newest notification", "order stack sort newest порядок уведомления новые стопка"],
                    ["Notification sounds", "system sounds beeps звуки уведомлений"]],
    apps: [["Icon theme", "icons retrosmart haiku papirus breeze значки иконки ретросмарт хайку"],
           ["Icon tint", "monochrome duotone recolor colorize palette launchpad dock тон оттенок монохром дуотон перекрасить иконки значки"],
           ["Tint Launchpad icons", "apps launcher scope лаунчпад приложения"], ["Tint dock icons", "dock scope док"],
           ["Tint panel launchers", "panel pinned scope панель закрепленные"],
           ["Pinned applications", "pin launchers закрепить"]],
    session: [["Shelf", "shelf drop zone staging pinned clipboard полка полку полки обмен закрепить буфер"], ["Capture shortcuts", "screenshot record скриншот запись"], ["Startup Apps", "autostart автозапуск"],
              ["Apps on workspaces", "workspace rules рабочие столы"], ["Default apps", "browser mail default по умолчанию браузер"]],
    agents: [["Accounts", "sign in sign-in login auth account subscription"],
             ["Budget", "usage quota limits"], ["Default agent", "system management antigravity agy claude codex"],
             ["Panel quota window", "ai chip bar pin quota 5h 7d"],
             ["Local models", "llm ollama"]],
    system: [["Doctor", "diagnostics health failed services"], ["NixOS", "generation rebuild update"],
             ["Time zone", "timezone clock"], ["Voice and machine spirit", "dictation whisper system management"]],
    modes: [["Recording", "music studio daw музыка студия запись"], ["Restore Normal", "normal reset обычный"]]
}
function normalized(text) {
    return text.toLowerCase().replace(/\u0451/g, "е").replace(/[-_./]+/g, " ").trim().replace(/\s+/g, " ")
}
function styleHint(target, style) {
    if (!style) return ""
    const scopes = {
        Lagoon: ["Island", "Island width"],
        BeOS: ["Deskbar", "Deskbar replicants", "Window tab double-click"],
        Plasma: ["Plasma panel", "Application launcher", "Task Manager style", "Inline System Tray", "Peek at Desktop button"],
        Classic: ["Panel size", "Panel opacity", "Rounded corners", "Panel shape"],
        Omarchy: ["Top bar style", "Top bar corner radius", "Clock position", "Frosted glass popups"],
        "Omarchy / Lagoon": ["Dock visibility", "Window grouping", "Dock icons", "Dock magnification", "Dock corner radius", "Position"]
    }
    for (const [label, targets] of Object.entries(scopes))
        if (targets.includes(target) && !label.toLowerCase().split(" / ").includes(style)) return label
    return ""
}
function matches(query, id, laptop = false, style = "") {
    const words = normalized(query).split(" ").filter(Boolean)
    if (!words.length) return []
    const hits = (items[id] || []).filter(i => {
        if (laptop && ["Video memory", "AI / GPU"].includes(i[0])) return false
        const haystack = normalized(i.join(" ")) + " " + i.join(" ").toLowerCase()
        return words.every(w => haystack.includes(w))
    }).map(i => {
        const scope = id === "panels" ? styleHint(i[0], style) : ""
        const hit = {target: i[0], title: i[2] || i[0]}
        if (scope) hit.scope = scope
        return hit
    })
    return hits.filter(hit => !hit.scope).concat(hits.filter(hit => hit.scope)).slice(0, 3)
}
function search(query, laptop = false) {
    const words = normalized(query).split(" ").filter(Boolean)
    return pages.filter(p => words.every(word => normalized(p.title + " " + p.keywords).includes(word))
        || matches(query, p.id, laptop).length > 0)
}
function page(id) { return pages.find(p => p.id === id) || pages[0] }
function target(query) {
    const text = query.toLowerCase()
    const targets = [[/palette studio|aether|wallpaper colors|цвета обоев/, "Palette Studio"],
        [/font size|размер шрифт/, "Font size (pt)"], [/font|шрифт/, "UI font"],
        [/spacing unit|шаг отступ/, "Spacing unit"], [/focus ring/, "Focus ring width"],
        [/radius|rounding|metrics|geometry|радиус|скруглен|метрик|геометр/, "UI metrics"],
        [/gap|гап|отступ/, "Between tiled windows"], [/microphone|микрофон/, "Microphone"],
        [/volume|громкость|output|наушники/, "Output"],
        [/bluetooth/, "Bluetooth"], [/keyboard|расклад|клавиат/, "Keyboard"], [/wallpaper|обои/, "Wallpaper"],
        [/battery|батаре/, "Battery"], [/idle|автоблок|засып|sleep/, "Lock and sleep"]]
    for (const pair of targets) if (pair[0].test(text)) return pair[1]
    return ""
}
