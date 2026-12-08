import csv
import os
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.utils import get_color_from_hex
from kivy.core.window import Window
from kivy.graphics import Color, RoundedRectangle
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.spinner import Spinner
from kivy.uix.scrollview import ScrollView
from kivy.uix.switch import Switch
from kivy.uix.popup import Popup
from kivy.uix.textinput import TextInput

from scanner_core import SYMBOLS, scan_all

try:
    from plyer import notification
except Exception:
    notification = None

BG = "#0A111D"
PANEL = "#111D2D"
PANEL2 = "#19283B"
TEXT = "#EAF0F8"
MUTED = "#91A2B8"
GREEN = "#38D9A9"
RED = "#FB7185"
GOLD = "#E9BD66"
BLUE = "#65A9FF"
DB_NAME = "gold_forex_ai.db"


def rgba(hex_color):
    return get_color_from_hex(hex_color)


def make_label(text, size=14, color=TEXT, bold=False, height=28):
    w = Label(text=str(text), color=rgba(color), font_size=sp(size), bold=bold,
              halign="left", valign="middle", size_hint_y=None, height=dp(height))
    w.bind(size=lambda inst, val: setattr(inst, "text_size", (val[0], None)))
    return w


class Panel(BoxLayout):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        with self.canvas.before:
            Color(*rgba(PANEL))
            self.bg = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(12)])
        self.bind(pos=self._update_bg, size=self._update_bg)

    def _update_bg(self, *_):
        self.bg.pos = self.pos
        self.bg.size = self.size


class ActionButton(Button):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.background_normal = ""
        self.background_down = ""
        self.background_color = rgba(BLUE)
        self.color = rgba("#06111D")
        self.bold = True
        self.font_size = sp(13)


class GhostButton(Button):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.background_normal = ""
        self.background_down = ""
        self.background_color = rgba(PANEL2)
        self.color = rgba(TEXT)
        self.font_size = sp(12)


class GoldForexAIApp(App):
    title = "Gold & Forex AI"

    def build(self):
        Window.clearcolor = rgba(BG)
        self.db_path = str(Path(self.user_data_dir) / DB_NAME)
        self.init_db()
        self.auto_event = None
        self.scan_busy = False
        self.last_results = []
        self.selected_detail = None
        self.last_alert_times = {}
        self.scan_count = 0
        self.refresh_seconds = 60

        self.root_box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        self.build_header()
        self.build_navigation()
        self.content = BoxLayout(orientation="vertical")
        self.root_box.add_widget(self.content)
        self.show_dashboard()
        self.footer = make_label(
            "EDUCATIONAL SIMULATION ONLY  •  No broker connection or trade execution",
            9, MUTED, False, 24
        )
        self.root_box.add_widget(self.footer)
        Clock.schedule_once(lambda dt: self.start_scan(), 1)
        return self.root_box

    def db(self):
        return sqlite3.connect(self.db_path)

    def init_db(self):
        with self.db() as con:
            con.execute("""CREATE TABLE IF NOT EXISTS scans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                scanned_at TEXT NOT NULL,
                market TEXT NOT NULL,
                bias TEXT NOT NULL,
                price TEXT,
                rsi TEXT,
                support TEXT,
                resistance TEXT,
                timeframe_agreement TEXT,
                scenario TEXT
            )""")
            con.execute("""CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                market TEXT NOT NULL,
                bias TEXT NOT NULL,
                agreement TEXT NOT NULL,
                message TEXT NOT NULL
            )""")
            con.execute("""CREATE TABLE IF NOT EXISTS preferences (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )""")

    def pref(self, key, default=""):
        with self.db() as con:
            row = con.execute("SELECT value FROM preferences WHERE key=?", (key,)).fetchone()
        return row[0] if row else default

    def set_pref(self, key, value):
        with self.db() as con:
            con.execute("INSERT OR REPLACE INTO preferences(key,value) VALUES(?,?)", (key, str(value)))

    def build_header(self):
        header = BoxLayout(size_hint_y=None, height=dp(54), spacing=dp(8))
        title_box = BoxLayout(orientation="vertical")
        title_box.add_widget(make_label("GOLD & FOREX AI", 19, TEXT, True, 27))
        title_box.add_widget(make_label("MARKET INTELLIGENCE TERMINAL  /  DEMO MODE", 9, MUTED, True, 18))
        header.add_widget(title_box)
        header.add_widget(make_label("● LOCAL", 10, GREEN, True, 24))
        self.root_box.add_widget(header)

    def build_navigation(self):
        nav = GridLayout(cols=4, spacing=dp(5), size_hint_y=None, height=dp(38))
        for title, callback in [
            ("DASHBOARD", self.show_dashboard),
            ("ALERTS", self.show_alerts),
            ("HISTORY", self.show_history),
            ("SETTINGS", self.show_settings),
        ]:
            b = GhostButton(text=title)
            b.bind(on_release=lambda _b, cb=callback: cb())
            nav.add_widget(b)
        self.root_box.add_widget(nav)

    def clear_content(self):
        self.content.clear_widgets()

    def add_heading(self, text, subtitle=None):
        self.content.add_widget(make_label(text, 14, GOLD, True, 28))
        if subtitle:
            self.content.add_widget(make_label(subtitle, 10, MUTED, False, 25))

    def make_scroll(self):
        scroll = ScrollView()
        holder = BoxLayout(orientation="vertical", spacing=dp(8), padding=(0, dp(3)), size_hint_y=None)
        holder.bind(minimum_height=holder.setter("height"))
        scroll.add_widget(holder)
        return scroll, holder

    def show_dashboard(self, *_):
        self.clear_content()
        self.add_heading("MARKET OVERVIEW", "Rule-based technical analysis across six timeframes")
        controls = GridLayout(cols=2, spacing=dp(7), size_hint_y=None, height=dp(82))
        self.market_spinner = Spinner(
            text="All markets", values=("All markets",) + tuple(SYMBOLS.keys()),
            background_normal="", background_color=rgba(PANEL2), color=rgba(TEXT),
            size_hint_y=None, height=dp(38), font_size=sp(12)
        )
        self.interval_spinner = Spinner(
            text=self.pref("refresh_interval", "60 seconds"),
            values=("60 seconds", "3 minutes", "5 minutes"),
            background_normal="", background_color=rgba(PANEL2), color=rgba(TEXT),
            size_hint_y=None, height=dp(38), font_size=sp(12)
        )
        controls.add_widget(self.market_spinner)
        controls.add_widget(self.interval_spinner)
        scan_btn = ActionButton(text="SCAN NOW", size_hint_y=None, height=dp(38))
        scan_btn.bind(on_release=self.start_scan)
        self.scan_button = scan_btn
        auto_box = BoxLayout(spacing=dp(4))
        auto_box.add_widget(make_label("AUTO", 11, MUTED, True, 36))
        self.auto_switch = Switch(active=self.pref("auto_refresh", "0") == "1",
                                  size_hint=(None, None), size=(dp(50), dp(36)))
        self.auto_switch.bind(active=self.toggle_auto)
        auto_box.add_widget(self.auto_switch)
        controls.add_widget(scan_btn)
        controls.add_widget(auto_box)
        self.content.add_widget(controls)
        self.interval_spinner.bind(text=self.on_interval_change)

        self.status = make_label("Ready. Tap SCAN NOW to analyse markets.", 10, MUTED, False, 25)
        self.content.add_widget(self.status)

        summary = GridLayout(cols=3, spacing=dp(6), size_hint_y=None, height=dp(64))
        self.summary_markets = make_label("—\nMARKETS", 10, TEXT, True, 58)
        self.summary_bull = make_label("—\nBULLISH", 10, GREEN, True, 58)
        self.summary_bear = make_label("—\nBEARISH", 10, RED, True, 58)
        for w in (self.summary_markets, self.summary_bull, self.summary_bear):
            card = Panel(padding=dp(7))
            card.add_widget(w)
            summary.add_widget(card)
        self.content.add_widget(summary)

        scroll, self.market_list = self.make_scroll()
        self.content.add_widget(scroll)
        self.render_market_cards()

    def render_market_cards(self):
        if not hasattr(self, "market_list"):
            return
        self.market_list.clear_widgets()
        if not self.last_results:
            self.market_list.add_widget(make_label(
                "No scan results yet. Connect to the internet and tap SCAN NOW.",
                12, MUTED, False, 54
            ))
            return
        for item in self.last_results:
            color = GREEN if "BULLISH" in item["bias"] else RED if "BEARISH" in item["bias"] else GOLD
            card = Panel(orientation="vertical", padding=dp(11), spacing=dp(3),
                         size_hint_y=None, height=dp(150))
            top = BoxLayout(size_hint_y=None, height=dp(25))
            top.add_widget(make_label(item["name"], 14, TEXT, True, 25))
            top.add_widget(make_label(item["bias"], 10, color, True, 25))
            card.add_widget(top)
            card.add_widget(make_label(
                f'Price {item["price_text"]}    RSI {item["rsi_text"]}    Agree: {item["timeframes_agree"]}',
                10, MUTED, False, 23
            ))
            card.add_widget(make_label(
                f'Support {item["support_text"]}    Resistance {item["resistance_text"]}',
                10, MUTED, False, 23
            ))
            card.add_widget(make_label(item["scenario"], 10, TEXT, False, 38))
            detail = GhostButton(text="VIEW ANALYSIS", size_hint_y=None, height=dp(28))
            detail.bind(on_release=lambda _b, data=item: self.show_detail(data))
            card.add_widget(detail)
            self.market_list.add_widget(card)

    def start_scan(self, *_):
        if self.scan_busy:
            return
        if hasattr(self, "scan_button"):
            self.scan_button.disabled = True
            self.scan_button.text = "SCANNING…"
        if hasattr(self, "status"):
            self.status.text = "Fetching prices and calculating indicators…"
        self.scan_busy = True
        selected = getattr(self, "market_spinner", None)
        chosen = selected.text if selected else "All markets"
        symbols = SYMBOLS if chosen == "All markets" else {chosen: SYMBOLS[chosen]}
        threading.Thread(target=self._scan_worker, args=(symbols,), daemon=True).start()

    def _scan_worker(self, symbols):
        try:
            from scanner_core import scan_all
            results = scan_all(symbols)
            Clock.schedule_once(lambda dt: self.finish_scan(results), 0)
        except Exception as exc:
            Clock.schedule_once(lambda dt: self.scan_failed(str(exc)), 0)

    def finish_scan(self, results):
        self.scan_busy = False
        self.scan_count += 1
        if hasattr(self, "scan_button"):
            self.scan_button.disabled = False
            self.scan_button.text = "SCAN NOW"
        self.last_results = results
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self.db() as con:
            for item in results:
                con.execute("""INSERT INTO scans
                    (scanned_at,market,bias,price,rsi,support,resistance,timeframe_agreement,scenario)
                    VALUES (?,?,?,?,?,?,?,?,?)""",
                    (stamp, item["name"], item["bias"], item["price_text"],
                     item["rsi_text"], item["support_text"], item["resistance_text"],
                     item["timeframes_agree"], item["scenario"]))
        if hasattr(self, "status"):
            self.status.text = f"Updated {datetime.now().strftime('%H:%M:%S')}  •  {len(results)} markets checked"
        if hasattr(self, "summary_markets"):
            self.summary_markets.text = f"{len(results)}\nMARKETS"
            self.summary_bull.text = f'{sum("BULLISH" in x["bias"] for x in results)}\nBULLISH'
            self.summary_bear.text = f'{sum("BEARISH" in x["bias"] for x in results)}\nBEARISH'
        self.render_market_cards()
        self.process_alerts(results)

    def scan_failed(self, message):
        self.scan_busy = False
        if hasattr(self, "scan_button"):
            self.scan_button.disabled = False
            self.scan_button.text = "SCAN NOW"
        if hasattr(self, "status"):
            self.status.text = "Scan failed. Check connection and try again."
        self.popup("Scanner error", message)

    def process_alerts(self, results):
        now = datetime.now()
        cooldown = int(self.pref("alert_cooldown_minutes", "60"))
        for item in results:
            if not item.get("alert"):
                continue
            key = item["name"] + "|" + item["bias"]
            last = self.last_alert_times.get(key)
            if last and (now - last).total_seconds() < cooldown * 60:
                continue
            self.last_alert_times[key] = now
            msg = (f'{item["bias"]} across {item["timeframes_agree"]}. '
                   f'Price {item["price_text"]}. Educational watch only.')
            with self.db() as con:
                con.execute("INSERT INTO alerts(created_at,market,bias,agreement,message) VALUES(?,?,?,?,?)",
                            (now.strftime("%Y-%m-%d %H:%M:%S"), item["name"],
                             item["bias"], item["timeframes_agree"], msg))
            self.notify(item["name"], msg)

    def notify(self, title, message):
        if self.pref("notifications", "1") != "1":
            return
        if notification:
            try:
                notification.notify(title=title, message=message[:240], timeout=8)
            except Exception:
                pass

    def show_detail(self, item):
        self.selected_detail = item
        content = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(7))
        content.add_widget(make_label(item["name"], 18, GOLD, True, 30))
        content.add_widget(make_label(item["bias"], 14, GREEN if "BULLISH" in item["bias"] else RED if "BEARISH" in item["bias"] else GOLD, True, 26))
        for text in [
            f'Last observed price: {item["price_text"]}',
            f'RSI (reference timeframe): {item["rsi_text"]}',
            f'Recent support: {item["support_text"]}',
            f'Recent resistance: {item["resistance_text"]}',
            f'Timeframe agreement: {item["timeframes_agree"]}',
            item["scenario"],
            "This is a rule-based observation, not a prediction or instruction to trade.",
        ]:
            content.add_widget(make_label(text, 11, TEXT, False, 35))
        close = ActionButton(text="CLOSE", size_hint_y=None, height=dp(40))
        popup = Popup(title="Market analysis", content=content, size_hint=(.92, .75))
        close.bind(on_release=popup.dismiss)
        content.add_widget(close)
        popup.open()

    def show_alerts(self, *_):
        self.clear_content()
        self.add_heading("ALERT CENTRE", "Multi-timeframe observations saved on this phone")
        scroll, holder = self.make_scroll()
        with self.db() as con:
            rows = con.execute("SELECT created_at,market,bias,agreement,message FROM alerts ORDER BY id DESC LIMIT 100").fetchall()
        if not rows:
            holder.add_widget(make_label("No alerts recorded yet.", 12, MUTED, False, 45))
        for created, market, bias, agreement, message in rows:
            card = Panel(orientation="vertical", padding=dp(10), spacing=dp(3),
                         size_hint_y=None, height=dp(100))
            card.add_widget(make_label(f"{market}  •  {bias}", 12, GOLD, True, 23))
            card.add_widget(make_label(f"{created}  |  {agreement}", 10, MUTED, False, 20))
            card.add_widget(make_label(message, 10, TEXT, False, 38))
            holder.add_widget(card)
        self.content.add_widget(scroll)
        clear = ActionButton(text="CLEAR ALERT HISTORY", size_hint_y=None, height=dp(40))
        clear.bind(on_release=self.clear_alerts)
        self.content.add_widget(clear)

    def clear_alerts(self, *_):
        with self.db() as con:
            con.execute("DELETE FROM alerts")
        self.show_alerts()

    def show_history(self, *_):
        self.clear_content()
        self.add_heading("SCAN HISTORY", "Latest 100 recorded market observations")
        scroll, holder = self.make_scroll()
        with self.db() as con:
            rows = con.execute("""SELECT scanned_at,market,bias,price,rsi,timeframe_agreement
                FROM scans ORDER BY id DESC LIMIT 100""").fetchall()
        if not rows:
            holder.add_widget(make_label("No scan history yet. Run a scan first.", 12, MUTED, False, 45))
        for created, market, bias, price, rsi_value, agree in rows:
            card = Panel(orientation="vertical", padding=dp(9), spacing=dp(2),
                         size_hint_y=None, height=dp(75))
            color = GREEN if "BULLISH" in bias else RED if "BEARISH" in bias else GOLD
            card.add_widget(make_label(f"{market}  •  {bias}", 11, color, True, 22))
            card.add_widget(make_label(f"{created}  |  Price {price}  |  RSI {rsi_value}", 10, MUTED, False, 20))
            card.add_widget(make_label(f"Agreement: {agree}", 9, TEXT, False, 18))
            holder.add_widget(card)
        self.content.add_widget(scroll)
        export = ActionButton(text="EXPORT HISTORY AS CSV", size_hint_y=None, height=dp(40))
        export.bind(on_release=self.export_history)
        self.content.add_widget(export)

    def export_history(self, *_):
        target = str(Path(self.user_data_dir) / "gold_forex_scan_history.csv")
        with self.db() as con, open(target, "w", newline="", encoding="utf-8") as f:
            rows = con.execute("SELECT scanned_at,market,bias,price,rsi,support,resistance,timeframe_agreement,scenario FROM scans ORDER BY id DESC").fetchall()
            writer = csv.writer(f)
            writer.writerow(["scanned_at","market","bias","price","rsi","support","resistance","timeframe_agreement","scenario"])
            writer.writerows(rows)
        self.popup("CSV exported", f"Saved inside app storage:\n{target}\nYou can use Android file sharing or a file manager to copy it.")

    def show_settings(self, *_):
        self.clear_content()
        self.add_heading("SETTINGS", "Configure local scanning and alert behaviour")
        scroll, holder = self.make_scroll()
        notif_row = BoxLayout(size_hint_y=None, height=dp(45))
        notif_row.add_widget(make_label("Push notifications", 12, TEXT, True, 40))
        notif = Switch(active=self.pref("notifications", "1") == "1",
                       size_hint=(None, None), size=(dp(50), dp(36)))
        notif.bind(active=lambda _w, val: self.set_pref("notifications", "1" if val else "0"))
        notif_row.add_widget(notif)
        holder.add_widget(notif_row)

        holder.add_widget(make_label("Alert cooldown", 12, GOLD, True, 28))
        cooldown = Spinner(text=self.pref("alert_cooldown_minutes", "60"),
                           values=("15", "30", "60", "120", "240"),
                           background_normal="", background_color=rgba(PANEL2),
                           color=rgba(TEXT), size_hint_y=None, height=dp(40))
        cooldown.bind(text=lambda _w, val: self.set_pref("alert_cooldown_minutes", val))
        holder.add_widget(cooldown)

        holder.add_widget(make_label("Data and privacy", 12, GOLD, True, 28))
        for line in [
            "• Prices are fetched from Yahoo Finance endpoints.",
            "• No broker login, account credentials or API keys are collected.",
            "• Scan and alert history is stored locally on this device.",
            "• Internet access is required for each scan.",
            "• Android may pause refresh when the app is closed or the phone sleeps.",
            "• This version does not run a background service.",
        ]:
            holder.add_widget(make_label(line, 10, MUTED, False, 36))

        holder.add_widget(make_label("Educational use only", 12, GOLD, True, 28))
        holder.add_widget(make_label(
            "The app identifies simple indicator conditions and recurring candle patterns. "
            "It does not use a trained prediction model. Signals can be wrong, incomplete, "
            "or based on delayed prices. Use demo/simulated trading only.",
            10, TEXT, False, 90
        ))
        self.content.add_widget(scroll)

    def toggle_auto(self, _switch, active):
        self.set_pref("auto_refresh", "1" if active else "0")
        if active:
            self.schedule_auto()
        elif self.auto_event:
            self.auto_event.cancel()
            self.auto_event = None

    def on_interval_change(self, _spinner, value):
        self.set_pref("refresh_interval", value)
        if getattr(self, "auto_switch", None) and self.auto_switch.active:
            self.schedule_auto()

    def schedule_auto(self):
        if self.auto_event:
            self.auto_event.cancel()
        seconds = {"60 seconds": 60, "3 minutes": 180, "5 minutes": 300}.get(
            getattr(self, "interval_spinner", None).text if hasattr(self, "interval_spinner") else "60 seconds", 60)
        self.auto_event = Clock.schedule_interval(lambda dt: self.start_scan(), seconds)

    def popup(self, title, message):
        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(10))
        box.add_widget(make_label(message, 11, TEXT, False, 100))
        close = ActionButton(text="CLOSE", size_hint_y=None, height=dp(40))
        pop = Popup(title=title, content=box, size_hint=(.9, .45))
        close.bind(on_release=pop.dismiss)
        box.add_widget(close)
        pop.open()


if __name__ == "__main__":
    GoldForexAIApp().run()
