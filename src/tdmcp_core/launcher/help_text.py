"""The launcher's help: a cheat sheet per tool, in Russian and English. Each line is 'keys — what they do'
(or a plain sentence). Settings → Help lists the topics; '?' in a tool opens its own topic; the very first
time the launcher opens it shows 'start' once. Kept as Python so the release's embedded code carries it."""

import json
import os

LANGS = ("ru", "en")
LANG_NAMES = {"ru": "русский", "en": "English"}

# (id, {lang: title}, {lang: [lines]})
TOPICS = (
    ("start",
     {"ru": "Как начать", "en": "Getting started"},
     {"ru": [
         "alt+shift+k (macOS) · ctrl+shift+space (Windows) — открыть лаунчер",
         "лягушка в верхней панели TD — тоже открывает лаунчер",
         "цвет лягушки — зелёная: всё работает · красная: нет связи с AI-клиентом · серая: сервер выключен",
         "печатайте сразу — ищет всё: инструменты, типы, операторы, библиотеку, изменения",
         "↑ ↓ — выбрать · Enter — выполнить · Esc — закрыть",
         "? — справка по инструменту, в котором вы сейчас",
         "Settings → Help — все темы справки, Help language — язык справки",
     ], "en": [
         "alt+shift+k (macOS) · ctrl+shift+space (Windows) — open the launcher",
         "the frog in TD's top bar — opens it too",
         "frog colour — green: all good · red: AI client not connected · grey: server off",
         "just type — searches everything: tools, types, operators, the library, changes",
         "↑ ↓ — choose · Enter — run · Esc — close",
         "? — help for the tool you are in",
         "Settings → Help — all help topics, Help language — its language",
     ]}),
    ("keys",
     {"ru": "Клавиши", "en": "Keys"},
     {"ru": [
         "↑ ↓ — выбрать строку · PageUp PageDown — на экран",
         "Enter или клик — выполнить",
         "→ — глубже · ← — назад",
         "Backspace на пустой строке — назад",
         "Tab или правый клик — действия со строкой",
         "cmd/ctrl+delete дважды — удалить или забыть выбранное",
         "Esc — закрыть лаунчер",
         "? на пустой строке — справка",
         "хоткей инструмента при открытом лаунчере — переключиться на этот инструмент",
     ], "en": [
         "↑ ↓ — choose a row · PageUp PageDown — a page at a time",
         "Enter or a click — run",
         "→ — deeper · ← — back",
         "Backspace on an empty line — back",
         "Tab or right click — actions for the row",
         "cmd/ctrl+delete twice — delete or forget the selection",
         "Esc — close the launcher",
         "? on an empty line — help",
         "a tool's hotkey while the launcher is open — switch to that tool",
     ]}),
    ("create",
     {"ru": "Create OP", "en": "Create OP"},
     {"ru": [
         "alt+shift+n или shift+tab — открыть сразу Create OP (macOS)",
         "куски имени — найти тип: a de ou → audiodeviceoutCHOP",
         "← → — семейство: все, TOP, CHOP, SOP, POP, DAT, COMP, MAT",
         "Enter — создать, потом кликнуть, куда поставить",
         "= и Enter — выделенный оператор становится дефолтом своего типа",
         "= — список своих дефолтов, Enter на строке — забыть",
         "cmd/ctrl+delete дважды на типе — забыть его дефолт",
         "«own default» в списке — у типа есть свой дефолт (~/.tdmcp/defaults, для всех проектов)",
     ], "en": [
         "alt+shift+n or shift+tab — open Create OP directly (macOS)",
         "pieces of a name — find the type: a de ou → audiodeviceoutCHOP",
         "← → — family: all, TOP, CHOP, SOP, POP, DAT, COMP, MAT",
         "Enter — create, then click where it goes",
         "= and Enter — the selected operator becomes its type's default",
         "= — your defaults, Enter on a row forgets it",
         "cmd/ctrl+delete twice on a type — forget its default",
         "'own default' in the list — the type has one (~/.tdmcp/defaults, every project)",
     ]}),
    ("search_op",
     {"ru": "Search OP", "en": "Search OP"},
     {"ru": [
         "alt+shift+f — открыть сразу Search OP (macOS)",
         "имя — ищет в сети, открытой в момент вызова, и глубже",
         "имя - тип — с фильтром по типу: noise - top",
         "↑ ↓ — редактор сети показывает выбранный оператор",
         "→ — войти в COMP · ← — выйти обратно",
         "Enter — перейти к оператору",
     ], "en": [
         "alt+shift+f — open Search OP directly (macOS)",
         "name — searches the network open when you called it, and below",
         "name - type — with a type filter: noise - top",
         "↑ ↓ — the network editor shows the selected operator",
         "→ — into a COMP · ← — back out",
         "Enter — go to the operator",
     ]}),
    ("search_code",
     {"ru": "Search Code", "en": "Search Code"},
     {"ru": [
         "alt+shift+g — открыть сразу Search Code (macOS)",
         "текст от двух символов — ищет во всех DAT проекта",
         "↑ ↓ — редактор сети показывает найденный DAT",
         "Enter — открыть DAT на этой строке",
     ], "en": [
         "alt+shift+g — open Search Code directly (macOS)",
         "two or more characters — searches every DAT of the project",
         "↑ ↓ — the network editor shows the DAT",
         "Enter — open the DAT at that line",
     ]}),
    ("local",
     {"ru": "Local — библиотека .tox", "en": "Local — .tox library"},
     {"ru": [
         "alt+shift+l — открыть сразу Local (macOS)",
         "Enter — вставить компонент, потом кликнуть, куда поставить",
         "+имя и Enter — сохранить выделенный COMP в библиотеку",
         "файлы компонента (видео, звук, картинки, шейдеры) копируются в library/assets",
         "библиотека — Settings → Library folder (по умолчанию Documents/tdmcp/library)",
         "папка на Google Drive или Dropbox — одна библиотека и один Recent Projects на всех машинах",
         "cmd/ctrl+delete дважды — убрать файл в library/.trash",
         "Tab — вставить, показать в Finder/Explorer, удалить",
     ], "en": [
         "alt+shift+l — open Local directly (macOS)",
         "Enter — insert the component, then click where it goes",
         "+name and Enter — save the selected COMP into the library",
         "its files (movies, audio, images, shaders) are copied into library/assets",
         "the library — Settings → Library folder (Documents/tdmcp/library by default)",
         "a folder on Google Drive or Dropbox — one library and one Recent Projects on every machine",
         "cmd/ctrl+delete twice — move the file to library/.trash",
         "Tab — insert, show in Finder/Explorer, delete",
     ]}),
    ("locations",
     {"ru": "Locations — закладки вида", "en": "Locations — saved views"},
     {"ru": [
         "+имя и Enter — запомнить текущий вид: сеть, положение, масштаб",
         "Enter — перейти к закладке",
         "cmd/ctrl+delete дважды — забыть закладку",
         "закладки хранятся в проекте",
     ], "en": [
         "+name and Enter — save the current view: network, position, zoom",
         "Enter — go there",
         "cmd/ctrl+delete twice — forget it",
         "saved with the project",
     ]}),
    ("recent",
     {"ru": "Recent Projects", "en": "Recent Projects"},
     {"ru": [
         "список — журнал tdmcp из папки библиотеки плюс недавние файлы TD",
         "справа — когда был открыт · на каком компьютере · сборка TD",
         "other computer — проект с другой машины; found here — нашёлся здесь по имени",
         "moved → — файл переехал, найден по имени; Enter откроет новый путь",
         "missing — файла нет и найти его не удалось",
         "Enter — открыть проект в этом TD (TD спросит про несохранённое)",
     ], "en": [
         "the list — tdmcp's journal in the library folder plus TD's recent files",
         "on the right — when it was open · on which computer · TD build",
         "other computer — a project from another machine; found here — found here by name",
         "moved → — the file moved and was found by name; Enter opens it there",
         "missing — gone and not found",
         "Enter — open it in this TD (TD asks about unsaved changes)",
     ]}),
    ("palette",
     {"ru": "Palette", "en": "Palette"},
     {"ru": [
         "имя — поиск по палитре Derivative",
         "Enter — вставить компонент, потом кликнуть, куда поставить",
     ], "en": [
         "a name — searches Derivative's palette",
         "Enter — insert, then click where it goes",
     ]}),
    ("changes",
     {"ru": "Changes — что менял Claude", "en": "Changes — what Claude changed"},
     {"ru": [
         "список — созданные, изменённые и удалённые Claude операторы, новые сверху",
         "↑ ↓ — редактор сети показывает оператор",
         "Enter — перейти к нему · gone — оператора уже нет",
         "cmd/ctrl+delete дважды — очистить список",
         "список хранится в проекте",
     ], "en": [
         "the list — operators Claude created, changed or deleted, newest first",
         "↑ ↓ — the network editor shows it",
         "Enter — go there · gone — it no longer exists",
         "cmd/ctrl+delete twice — clear the list",
         "saved with the project",
     ]}),
    ("actions",
     {"ru": "Действия со строкой (Tab)", "en": "Row actions (Tab)"},
     {"ru": [
         "Tab или правый клик — список действий для выбранной строки",
         "оператор — перейти, скопировать путь, открыть параметры",
         "DAT из Search Code — открыть, перейти, скопировать путь",
         "файл библиотеки — вставить, показать в Finder/Explorer, удалить",
         "тип оператора — создать, сохранить или забыть свой дефолт",
         "Tab или ← — назад",
     ], "en": [
         "Tab or right click — what can be done with the selected row",
         "operator — go to, copy path, open parameters",
         "DAT from Search Code — open, go to, copy path",
         "library file — insert, show in Finder/Explorer, delete",
         "operator type — create, save or forget its default",
         "Tab or ← — back",
     ]}),
    ("copy_paths",
     {"ru": "Copy paths", "en": "Copy paths"},
     {"ru": [
         "Enter — пути выделенных операторов в буфер обмена, через запятую",
         "cmd/ctrl+shift+c — то же в любом месте TD (обычный cmd+c остаётся копированием TD)",
         "при нескольких открытых TD путь начинается с проекта: NewProject.1:/project1/noise1",
     ], "en": [
         "Enter — paths of the selected operators to the clipboard, comma-separated",
         "cmd/ctrl+shift+c — the same anywhere in TD (plain cmd+c stays TD's copy)",
         "with several TDs open a path starts with the project: NewProject.1:/project1/noise1",
     ]}),
    ("settings",
     {"ru": "Settings", "en": "Settings"},
     {"ru": [
         "Enter — переключить или выполнить",
         "порт, хоткей, автосохранение — сначала напечатать значение, потом Enter",
         "хоткей: например alt+shift+n · off — выключить · default — вернуть стандартный",
         "Connect AI clients — зарегистрировать сервер в Claude Code, Codex и Antigravity",
         "Library folder — путь и Enter, или Enter без текста — выбрать папку в окне",
         "после смены папки Enter ещё раз — скопировать туда старую библиотеку",
         "Reload tdmcp — перечитать код и скрипты компонента",
         "Check for updates — проверить и установить обновление с GitHub Releases",
         "Help language — переключить язык справки",
     ], "en": [
         "Enter — toggle or run",
         "port, hotkey, autosave — type the value first, then Enter",
         "hotkey: e.g. alt+shift+n · off — none · default — back to the standard one",
         "Connect AI clients — register the server in Claude Code, Codex and Antigravity",
         "Library folder — a path and Enter, or Enter alone — pick the folder in a dialog",
         "after changing it, Enter again — copy the old library there",
         "Reload tdmcp — reload the code and the component's scripts",
         "Check for updates — check and install updates from GitHub Releases",
         "Help language — switch the help's language",
     ]}),
    ("extras",
     {"ru": "Автосохранение и колесо мыши", "en": "Autosave and the mouse wheel"},
     {"ru": [
         "автосохранение — раз в 10 минут, если были изменения, /project1 сохраняется в Backup/",
         "в Backup/ хранятся 20 последних .tox; вернуть — перетащить .tox в новый проект",
         "интервал — Settings → Autosave, 0 — выключить",
         "alt + колесо над параметром — менять значение",
         "+ shift — шаг мельче · + cmd/ctrl — шаг крупнее",
     ], "en": [
         "autosave — every 10 minutes, when something changed, /project1 goes into Backup/",
         "Backup/ keeps the newest 20 .tox; to restore, drop one into a new project",
         "the interval — Settings → Autosave, 0 turns it off",
         "alt + wheel over a parameter — change its value",
         "+ shift — finer steps · + cmd/ctrl — coarser",
     ]}),
)

# the topic '?' opens in each launcher mode; None opens the list of topics
FOR_MODE = {
    "root": None, "settings": "settings", "create": "create", "search_op": "search_op",
    "search_code": "search_code", "local": "local", "locations": "locations", "recent": "recent",
    "palette": "palette", "changes": "changes", "actions": "actions", "copy_paths": "copy_paths",
}

WRAP = 84


def lang_of(text):
    return text if text in LANGS else LANGS[0]


def topic_ids():
    return [tid for tid, _titles, _lines in TOPICS]


def title(tid, lang):
    for key, titles, _lines in TOPICS:
        if key == tid:
            return titles[lang_of(lang)]
    return tid


def lines(tid, lang):
    for key, _titles, texts in TOPICS:
        if key == tid:
            return list(texts[lang_of(lang)])
    return []


def wrap(line, width=WRAP):
    """A long line as several rows; continuation rows are indented."""
    rows, rest = [], line
    while len(rest) > width:
        cut = rest.rfind(" ", 0, width)
        cut = cut if cut > width // 2 else width
        rows.append(rest[:cut].rstrip())
        rest = "    " + rest[cut:].lstrip()
    rows.append(rest)
    return rows


def search(query, lang):
    """[(tid, line index or None, text)]: topics whose title has every word of query, then lines that do."""
    words = [w for w in query.lower().split() if w]
    if not words:
        return []
    titles, found = [], []
    for tid, titles_by_lang, texts in TOPICS:
        name = titles_by_lang[lang_of(lang)]
        if all(w in name.lower() for w in words):
            titles.append((tid, None, name))
        for index, line in enumerate(texts[lang_of(lang)]):
            if all(w in line.lower() for w in words):
                found.append((tid, index, line))
    return titles + found


# -- what the user chose: ~/.tdmcp/help.json {"lang": "ru", "seen": true} -------------------------------

def prefs_file():
    return os.path.join(os.path.expanduser("~"), ".tdmcp", "help.json")


def load_prefs(path=None):
    try:
        with open(path or prefs_file(), encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_prefs(changes, path=None):
    data = dict(load_prefs(path), **changes)
    target = path or prefs_file()
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    return data


def first_time(path=None):
    """True once per user: the launcher's very first opening shows 'start'."""
    if load_prefs(path).get("seen"):
        return False
    save_prefs({"seen": True}, path)
    return True
