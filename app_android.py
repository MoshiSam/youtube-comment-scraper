"""
app_android.py — Interfaz gráfica para Android (Kivy)
======================================================
Para compilar a APK con Buildozer, copia este archivo como main.py
a la carpeta android/ y sigue las instrucciones del README.
"""

import json
import re
import threading
from collections import Counter
from urllib.parse import parse_qs, urlparse

import requests
from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.graphics import Color, Rectangle


# ══════════════════════════════════════════════
#  Scraping (incluido en este archivo para que
#  Buildozer solo necesite un .py)
# ══════════════════════════════════════════════

INNERTUBE_API_URL = "https://www.youtube.com/youtubei/v1/next"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)
INNERTUBE_CONTEXT = {
    "client": {
        "hl": "es", "gl": "US",
        "clientName": "WEB",
        "clientVersion": "2.20241210.00.00",
    }
}
HEADERS = {
    "User-Agent": USER_AGENT,
    "Content-Type": "application/json",
    "X-YouTube-Client-Name": "1",
    "X-YouTube-Client-Version": "2.20241210.00.00",
    "Origin": "https://www.youtube.com",
    "Referer": "https://www.youtube.com/",
}


def _extract_video_id(url):
    url = url.strip()
    m = re.match(r"(?:https?://)?youtu\.be/([A-Za-z0-9_-]{11})", url)
    if m:
        return m.group(1)
    parsed = urlparse(url)
    if "youtube.com" in parsed.netloc:
        qs = parse_qs(parsed.query)
        if "v" in qs:
            return qs["v"][0]
        m2 = re.search(r"/shorts/([A-Za-z0-9_-]{11})", parsed.path)
        if m2:
            return m2.group(1)
    if re.match(r"^[A-Za-z0-9_-]{11}$", url):
        return url
    raise ValueError(f"No se pudo extraer un video ID de: {url}")


def _get_initial_data(video_id, session):
    resp = session.get(
        f"https://www.youtube.com/watch?v={video_id}",
        headers={"User-Agent": USER_AGENT},
    )
    resp.raise_for_status()
    match = re.search(r"var ytInitialData\s*=\s*(\{.*?\});\s*</script>", resp.text, re.DOTALL)
    if not match:
        match = re.search(r'window\["ytInitialData"\]\s*=\s*(\{.*?\});\s*</script>', resp.text, re.DOTALL)
    if not match:
        raise RuntimeError("No se encontró ytInitialData.")
    return json.loads(match.group(1))


def _find_cont_tokens(obj, tokens):
    if isinstance(obj, dict):
        if "continuationCommand" in obj:
            tok = obj["continuationCommand"].get("token")
            if tok and len(tok) > 50:
                tokens.append(tok)
        for v in obj.values():
            _find_cont_tokens(v, tokens)
    elif isinstance(obj, list):
        for item in obj:
            _find_cont_tokens(item, tokens)


def _find_section_continuation(data):
    try:
        tabs = data["contents"]["twoColumnWatchNextResults"]["results"]["results"]["contents"]
        for item in tabs:
            for c in item.get("itemSectionRenderer", {}).get("contents", []):
                if "continuationItemRenderer" in c:
                    token = (c["continuationItemRenderer"]
                             .get("continuationEndpoint", {})
                             .get("continuationCommand", {})
                             .get("token"))
                    if token:
                        return token
    except (KeyError, TypeError):
        pass
    tokens = []
    _find_cont_tokens(data, tokens)
    return tokens[0] if tokens else None


def _parse_comments(resp_data):
    comments = []
    mutations = (resp_data.get("frameworkUpdates", {})
                 .get("entityBatchUpdate", {})
                 .get("mutations", []))
    for m in mutations:
        cep = m.get("payload", {}).get("commentEntityPayload")
        if not cep:
            continue
        name = cep.get("author", {}).get("displayName", "")
        text = cep.get("properties", {}).get("content", {}).get("content", "")
        if name:
            comments.append({"author": name, "text": text})
    return comments


def _find_next_cont(resp_data):
    for ep in resp_data.get("onResponseReceivedEndpoints", []):
        for key in ["reloadContinuationItemsCommand", "appendContinuationItemsAction"]:
            for item in ep.get(key, {}).get("continuationItems", []):
                if "continuationItemRenderer" in item:
                    cir = item["continuationItemRenderer"]
                    tok = (cir.get("continuationEndpoint", {})
                           .get("continuationCommand", {}).get("token"))
                    if tok:
                        return tok
                    tok2 = (cir.get("button", {}).get("buttonRenderer", {})
                            .get("command", {}).get("continuationCommand", {}).get("token"))
                    if tok2:
                        return tok2
    return None


def extract_comments(url, progress_cb=None, stop_event=None):
    video_id = _extract_video_id(url)
    session = requests.Session()
    data = _get_initial_data(video_id, session)
    cont = _find_section_continuation(data)
    if not cont:
        raise RuntimeError("No se encontró sección de comentarios.")

    counter = Counter()
    total = 0
    empty = 0

    while cont:
        if stop_event and stop_event.is_set():
            break
        resp = session.post(INNERTUBE_API_URL, headers=HEADERS,
                            json={"context": INNERTUBE_CONTEXT, "continuation": cont}, timeout=30)
        resp.raise_for_status()
        rd = resp.json()
        comments = _parse_comments(rd)
        if not comments:
            empty += 1
            if empty >= 3:
                break
        else:
            empty = 0
        for c in comments:
            counter[c["author"]] += 1
            total += 1
        cont = _find_next_cont(rd)
        if progress_cb:
            progress_cb(total)

    return counter, total


# ══════════════════════════════════════════════
#  Interfaz Kivy
# ══════════════════════════════════════════════

C_BG = (0.102, 0.102, 0.180, 1)
C_BG2 = (0.086, 0.129, 0.243, 1)
C_BTN = (0.914, 0.271, 0.376, 1)
C_FG = (0.878, 0.878, 0.878, 1)
C_DIM = (0.533, 0.533, 0.533, 1)


class ResultRow(BoxLayout):
    def __init__(self, rank, user, count, bg_color, **kwargs):
        super().__init__(orientation="horizontal", size_hint_y=None, height=dp(40), **kwargs)
        with self.canvas.before:
            Color(*bg_color)
            self._bg = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._update_bg, size=self._update_bg)

        self.add_widget(Label(text=str(rank), size_hint_x=0.12, color=C_FG, font_size=dp(14)))
        self.add_widget(Label(text=user, size_hint_x=0.63, color=C_FG, font_size=dp(14),
                              halign="left", text_size=(None, None)))
        self.add_widget(Label(text=str(count), size_hint_x=0.25, color=C_FG, font_size=dp(14)))

    def _update_bg(self, *_):
        self._bg.pos = self.pos
        self._bg.size = self.size


class YTScraperApp(App):
    def build(self):
        self.title = "YT Comment Scraper"
        Window.clearcolor = C_BG

        self._stop = threading.Event()
        self._data = Counter()

        root = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(10))

        root.add_widget(Label(
            text="🎬 YouTube Comment Scraper",
            font_size=dp(20), color=C_BTN, size_hint_y=None, height=dp(36),
            halign="left", text_size=(Window.width - dp(32), None),
        ))
        root.add_widget(Label(
            text="Analiza comentarios sin API Key",
            font_size=dp(12), color=C_DIM, size_hint_y=None, height=dp(20),
            halign="left", text_size=(Window.width - dp(32), None),
        ))

        input_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(44), spacing=dp(8))
        self.url_input = TextInput(
            hint_text="Pega la URL del video aquí…",
            multiline=False, font_size=dp(14),
            background_color=C_BG2, foreground_color=C_FG,
            cursor_color=C_FG, hint_text_color=C_DIM,
        )
        self.btn_go = Button(
            text="Analizar", size_hint_x=0.3,
            background_color=C_BTN, color=(1, 1, 1, 1),
            font_size=dp(14), bold=True,
        )
        self.btn_go.bind(on_press=self._on_analyze)
        input_row.add_widget(self.url_input)
        input_row.add_widget(self.btn_go)
        root.add_widget(input_row)

        self.status = Label(
            text="Ingresa una URL para comenzar.",
            font_size=dp(12), color=C_DIM,
            size_hint_y=None, height=dp(24),
            halign="left", text_size=(Window.width - dp(32), None),
        )
        root.add_widget(self.status)

        header = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(32))
        with header.canvas.before:
            Color(0.059, 0.204, 0.376, 1)
            header._bg = Rectangle(pos=header.pos, size=header.size)
        header.bind(pos=lambda *_: setattr(header._bg, "pos", header.pos),
                    size=lambda *_: setattr(header._bg, "size", header.size))
        header.add_widget(Label(text="#", size_hint_x=0.12, bold=True, font_size=dp(13), color=(1,1,1,1)))
        header.add_widget(Label(text="Usuario", size_hint_x=0.63, bold=True, font_size=dp(13),
                                color=(1,1,1,1), halign="left"))
        header.add_widget(Label(text="Comentarios", size_hint_x=0.25, bold=True, font_size=dp(13),
                                color=(1,1,1,1)))
        root.add_widget(header)

        self.scroll = ScrollView(size_hint=(1, 1))
        self.results_box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=0)
        self.results_box.bind(minimum_height=self.results_box.setter("height"))
        self.scroll.add_widget(self.results_box)
        root.add_widget(self.scroll)

        return root

    def _on_analyze(self, _btn):
        url = self.url_input.text.strip()
        if not url:
            self.status.text = "⚠️ Ingresa una URL."
            return

        self.results_box.clear_widgets()
        self._stop.clear()
        self.btn_go.disabled = True
        self.status.text = "⏳ Extrayendo comentarios…"

        t = threading.Thread(target=self._run, args=(url,), daemon=True)
        t.start()

    def _run(self, url):
        try:
            counter, total = extract_comments(
                url,
                progress_cb=lambda n: Clock.schedule_once(
                    lambda _: setattr(self.status, "text", f"⏳ {n:,} comentarios…"), 0),
                stop_event=self._stop,
            )
            Clock.schedule_once(lambda _: self._show_results(counter, total), 0)
        except Exception as e:
            Clock.schedule_once(lambda _: self._show_error(str(e)), 0)

    def _show_results(self, counter, total):
        self.btn_go.disabled = False
        self._data = counter
        if not counter:
            self.status.text = "⚠️ No se encontraron comentarios."
            return

        self.results_box.clear_widgets()
        for i, (user, count) in enumerate(counter.most_common(), 1):
            bg = C_BG2 if i % 2 == 0 else C_BG
            self.results_box.add_widget(ResultRow(i, user, count, bg))

        self.status.text = f"✅ {total:,} comentarios de {len(counter):,} usuarios."

    def _show_error(self, msg):
        self.btn_go.disabled = False
        self.status.text = f"❌ Error: {msg[:80]}"


if __name__ == "__main__":
    YTScraperApp().run()
