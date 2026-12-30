"""Background service: decides what the screen shows, uploads it, runs the lighting, and keeps
the settings. The window (gui.py) only reads status() and calls the action methods."""
import asyncio
import base64
import collections
import ctypes
import hashlib
import io
import json
import threading
import time
from pathlib import Path

from . import i18n, qmk, render
from .keyboard import Keyboard, NotConnected, screen_blob
from .screencap import fullscreen_state
from .lights import Lights, hex_rgb
from .sources import Media, Notice, Notifications

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config.json"
SCREEN_STATE = ROOT / ".screen_state"  # hash of the picture last uploaded in full

DEFAULTS = {
    "language": "ru",  # "ru" (default) or "en": interface, screen and log language
    "screen_music": True,
    "music_sources": "music",  # "music": music players only; "all": browsers and video players too
    "pause_to_idle_seconds": 120,
    "screen_notifications": True,
    "notify_apps": ["outlook", "mail", "почта", "teams", "discord", "telegram", "whatsapp", "slack", "gmail"],
    "notice_seconds": 20,
    "key_flash_on_notice": True,
    "idle_style": "quote",
    "idle_custom": "",
    "quote_minutes": 30,
    "clock_minutes": 5,
    "animated_screens": False,
    "settle_seconds": 4,
    "max_uploads_per_hour": 30,
    "light_mode": "wave",
    "light_color": "#7c5cff",
    "light_color2": "#00e0ff",
    "light_speed": 3,
    "light_brightness": 100,
    "visualizer_style": "rainbow",
    "screen_light_style": "zones",  # "zones": each key copies its part of the monitor; "single"
    "screen_boost": 60,  # percent: 0 keeps the screen's own dull averages, 100 is full power
    "screen_fallback": "wave",  # light mode while a game in exclusive fullscreen hides the screen
    "screen_dark_off": True,
    "screen_dark_level": 12,  # percent of full brightness below which a key stays off
    "gif_max_frames": 24,  # stock: ~1.1 s of upload per frame
    "gif_keyboard_frames": qmk.ANIM_FRAMES,  # QMK: thin only what doesn't fit
    "hold_screen_in_games": True,
    "qmk_effect": 3,
    "qmk_color": "#ff2060",
    "qmk_brightness": 100,  # percent
    "qmk_speed": 50,  # percent
    "hw_mode": 8,
    "hw_color": "#ff2060",
    "hw_rainbow": True,
    "hw_brightness": 5,
    "hw_speed": 3,
    "hw_direction": 0,
    "custom_keys": {},
    "key_palette": [],  # QMK: "#rrggbb" per LED, empty until first painted
    "sync_time_on_start": True,
    "keyboard_load": "normal",  # "gentle": fewer screen uploads and lighter live lighting
}

MUSIC_APPS = ("music", "spotify", "aimp", "foobar", "vlc", "winamp", "deezer", "tidal", "itunes", "soundcloud")
# Uploading takes ~1 s per frame and the keyboard shows "Loading" meanwhile
UPLOADING = threading.Lock()


def in_fullscreen():
    return fullscreen_state() in (2, 3, 4, 7)


def load_config():
    cfg = dict(DEFAULTS)
    if CONFIG.exists():
        try:
            saved = json.loads(CONFIG.read_text(encoding="utf-8"))
        except ValueError:
            saved = {}
        # settings files from the first version used these names
        renames = {"idle_animation": "idle_style"}
        cfg.update({renames.get(k, k): v for k, v in saved.items() if renames.get(k, k) in DEFAULTS})
        if "pause_to_idle_minutes" in saved and "pause_to_idle_seconds" not in saved:
            cfg["pause_to_idle_seconds"] = saved["pause_to_idle_minutes"] * 60
    if cfg["language"] not in ("ru", "en"):
        cfg["language"] = "ru"
    if cfg["idle_style"] not in render.IDLE:
        cfg["idle_style"] = "quote"
    return cfg


class Service:
    REPORT_EVERY = 15

    def __init__(self):
        self.cfg = load_config()
        i18n.set_language(self.cfg["language"])
        self.kb = None
        self.connected = False
        self.logs = collections.deque(maxlen=200)
        self.progress = None  # (done, total) while uploading
        self.preview = None  # data URL of what the screen shows
        self.screen_title = ""
        self.track = None
        self.uploads = []
        self.shown = None
        self.want, self.want_since = None, 0.0
        self.notice, self.notice_more, self.notice_until = None, 0, 0.0
        self.paused_since = None
        self.force = False
        self.upload = None  # future of the running upload
        self.uploading = None  # the screen it is sending
        self.cancel = threading.Event()
        self.retry_at = 0.0
        self.held = False  # a fullscreen game is open, so screen uploads wait
        self.save_timer = self.palette_timer = None
        self.gif_progress, self.gif_message, self.gif_done_until = None, "", 0.0
        self.report_at = time.monotonic()
        self.lights = Lights(lambda: self.kb, lambda: self.cfg, self.log)
        self.text_shown, self.text_at = None, 0.0  # QMK: what the screen shows, and when it was sent

    # ------------------------------------------------------------ plumbing

    def log(self, msg):
        line = f"{time.strftime('%H:%M:%S')}  {i18n.tr(msg)}"
        self.logs.append(line)
        try:
            print(line, flush=True)
        except (UnicodeError, ValueError, OSError):
            pass  # without a console pywebview swaps stdout for a cp1251 devnull: 르세라핌 crashes print
        try:
            with open(ROOT / "ak820.log", "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError:
            pass

    def save(self):
        CONFIG.write_text(json.dumps(self.cfg, ensure_ascii=False, indent=2), encoding="utf-8")

    def start(self):
        threading.Thread(target=lambda: asyncio.run(self._loop()), daemon=True).start()
        self.lights.start()

    def background(self, fn, *args):
        def run():
            try:
                fn(*args)
            except Exception as e:
                self.log(f"ошибка: {e}")
        threading.Thread(target=run, daemon=True).start()

    def connect(self):
        if self.kb:
            return
        try:
            path = qmk.find()
            self.kb = qmk.QmkKeyboard(path) if path else Keyboard()
        except (NotConnected, OSError) as e:
            if self.connected is not None:
                msg = str(e)
                if self.cfg["language"] == "ru":
                    msg = msg.replace("AK820 Pro is on Bluetooth: plug in the USB cable",
                                      "Клавиатура подключена по Bluetooth — подключите USB-кабель") \
                             .replace("AK820 Pro not found: plug it in with the USB cable",
                                      "Клавиатура не найдена — подключите её USB-кабелем")
                self.log(msg)
            self.connected = None
            return
        self.connected = True
        if getattr(self.kb, "qmk", False):
            fixed = self.kb.match_printed_keys()
            self.kb.bind_anim_key()
            if self.cfg["key_palette"]:
                self.kb.set_palette([hex_rgb(c) for c in self.cfg["key_palette"]])
            if fixed:
                self.log(f"клавиши приведены к надписям: {fixed}")
        self.shown = None
        self.text_shown = ()  # unknown: clears whatever was left on the screen
        self.log("клавиатура подключена")
        if self.cfg["sync_time_on_start"]:
            self.kb.sync_time()
            self.log("часы клавиатуры синхронизированы")

    def lost(self, e):
        self.log(f"связь с клавиатурой потеряна ({e})")
        self.kb, self.connected, self.shown = None, None, None

    # ------------------------------------------------------------ what to show

    def is_music(self, track):
        return self.cfg["music_sources"] == "all" or any(a in track.app.lower() for a in MUSIC_APPS)

    def limits(self):
        """Settings after the gentle mode's caps. Gentle mode trades freshness for fewer flash
        writes and less USB traffic; the keyboard's own memory and chip can't be extended."""
        cfg = self.cfg
        if cfg["keyboard_load"] != "gentle":
            return {"uploads": cfg["max_uploads_per_hour"], "settle": cfg["settle_seconds"],
                    "clock": cfg["clock_minutes"], "animated": cfg["animated_screens"], "count_more": True}
        return {"uploads": min(cfg["max_uploads_per_hour"], 15), "settle": max(cfg["settle_seconds"], 8),
                "clock": max(cfg["clock_minutes"], 10), "animated": False, "count_more": False}

    def music_visible(self):
        cfg, t = self.cfg, self.track
        if not (cfg["screen_music"] and t and self.is_music(t)):
            return False
        idle_after = cfg["pause_to_idle_seconds"]
        return t.playing or not idle_after or bool(
            self.paused_since and time.time() - self.paused_since < idle_after)

    def text_tick(self):
        """QMK firmware: nothing goes through flash, so the screen simply follows what is happening.
        The firmware drops the text after ~3 minutes of silence, hence the keepalive."""
        now = time.monotonic()
        if self.gif_progress:
            done, total = self.gif_progress
            en = self.cfg["language"] == "en"
            wanted = (f"Uploading GIF {100 * done // total}%" if en else f"Zagruzka GIF {100 * done // total}%",
                      "Do not press Fn+G" if en else "Ne nazhimayte Fn+G", qmk.ICON_NONE)
            title = "Загрузка GIF"
        elif now < self.gif_done_until:
            en = self.cfg["language"] == "en"
            wanted, title = (("GIF ready", "Turn on: Fn+G", qmk.ICON_NONE) if en
                             else ("GIF gotova", "Vklyuchit: Fn+G", qmk.ICON_NONE)), "GIF загружена"
        elif self.notice and now < self.notice_until:
            n = self.notice
            wanted = (n.app, " ".join(n.lines), qmk.ICON_NONE)
            title = f"Уведомление: {n.app}"
        elif self.music_visible():
            t = self.track
            icon = qmk.ICON_PLAY if t.playing else qmk.ICON_PAUSE
            wanted = (t.artist, t.title, icon) if t.artist else (t.title, "", icon)
            title = f"Музыка: {t.title}"
        else:
            wanted, title = None, "Часы клавиатуры"
        if wanted == self.text_shown and now - self.text_at < 30:
            return
        if wanted:
            self.kb.text(*wanted)
        else:
            self.kb.clear_text()
            self.kb.playback(0)
        if wanted != self.text_shown:
            self.log(f"экран: {title}")
        self.text_shown, self.text_at, self.screen_title = wanted, now, title

    def upload_gif(self, path):
        """QMK: the GIF goes to the keyboard's own flash and plays there with Fn+G. Lighting and
        text keep working during the upload, unlike on the stock firmware."""
        kb = self.kb
        if not getattr(kb, "qmk", False) or self.gif_progress:
            return
        self.log(f"загрузка GIF: {Path(path).name}")
        self.gif_progress = (0, 1)
        self.gif_message = i18n.tr("Загрузка началась, не нажимайте Fn+G")
        try:
            frames = render.load_image(path, self.cfg["gif_keyboard_frames"], qmk.ANIM_FRAMES)
            blob, picked = render.animation_blob(frames, qmk.ANIM_FRAMES)
            t = time.monotonic()
            minutes = max(1, round(len(picked) * 6 / 60))
            self.gif_message = i18n.tr(f"{len(picked)} кадров, примерно {minutes} мин. Не нажимайте Fn+G")
            kb.write_flash(qmk.ANIM_SLOT, blob, lambda d, n: setattr(self, "gif_progress", (d, n)))
            key = "включается Fn+G" if kb.bind_anim_key() else "Fn+G занят, назначьте Anim в VIA"
            self.log(f"GIF на клавиатуре: {len(picked)} кадр. за {time.monotonic() - t:.0f} с, {key}")
            self.gif_message = i18n.tr(f"Готово: {len(picked)} кадров, проверено. Включить: Fn+G")
            self.gif_done_until = time.monotonic() + 20
        except (OSError, ValueError, qmk.AnimationPlaying) as e:
            self.gif_message = i18n.tr(f"Загрузка не завершена, GIF неполная. {e}")
            self.log(f"GIF не загружена: {e}")
        finally:
            self.gif_progress = None

    def desired(self):
        cfg, lim, now = self.cfg, self.limits(), time.time()
        if self.notice and time.monotonic() < self.notice_until:
            # in gentle mode a burst of messages from one chat doesn't re-upload just for "+N"
            n, more = self.notice, self.notice_more if lim["count_more"] else 0
            return ("notice", n.id if lim["count_more"] else n.app, more), f"Уведомление: {n.app}", \
                lambda: render.notification(n, more, lim["animated"])
        t = self.track
        if self.music_visible():
            return ("track", t.title, t.artist), f"Музыка: {t.title}", \
                lambda: render.now_playing(t, 6 if lim["animated"] else 1)
        style = cfg["idle_style"]
        seed = int(now // (max(1, cfg["quote_minutes"]) * 60))
        tick = int(now // (max(1, lim["clock"]) * 60)) if style == "quote_clock" else 0
        day = time.strftime("%Y%m%d") if style.startswith("quote") else ""
        frames = cfg["gif_max_frames"]
        return ("idle", style, seed, tick, day, cfg["idle_custom"], frames), render.IDLE[style], \
            lambda: render.idle(style, seed, cfg["idle_custom"], frames)

    def may_upload(self, urgent, essential=False):
        now = time.monotonic()
        self.uploads = [t for t in self.uploads if now - t < 3600]
        # the hourly cap is for background refreshes (clock, quotes, animations): a track or message
        # the user is waiting for must not be dropped, or the screen keeps showing the old one
        capped = len(self.uploads) >= self.limits()["uploads"]
        if capped and not self.force and (not essential or self.cfg["keyboard_load"] == "gentle"):
            return False
        gap = 3 if essential else 8
        return urgent or self.force or not self.uploads or now - self.uploads[-1] >= gap

    def show(self, key, title, make):
        frames = make()
        buf = io.BytesIO()
        render.save_gif(frames, buf, fmt="GIF")
        self.preview = "data:image/gif;base64," + base64.b64encode(buf.getvalue()).decode()
        blob = screen_blob(frames)
        digest = hashlib.sha1(blob).hexdigest()
        if digest == self.last_upload() and not self.force:
            # the keyboard already holds exactly this picture (e.g. after restarting the program)
            self.log(f"экран: {title} — уже на клавиатуре, загрузка не нужна")
            self.shown, self.screen_title = key, title
            return
        t = time.monotonic()
        self.log(f"экран: {title}")
        self.uploads.append(time.monotonic())
        with UPLOADING:
            self.progress = (0, 1)
            SCREEN_STATE.unlink(missing_ok=True)  # an interrupted upload must not count as done
            try:
                done = self.kb.upload_screen(blob, lambda i, n: setattr(self, "progress", (i, n)),
                                             self.cancel.is_set)
            finally:
                self.progress = None
            if done:
                SCREEN_STATE.write_text(digest)
        if not done:
            self.log(f"загрузка прервана через {time.monotonic() - t:.1f} с: есть экран новее")
            self.shown = None
            return
        self.log(f"экран обновлён за {time.monotonic() - t:.1f} с ({len(frames)} кадр.)")
        self.shown, self.screen_title, self.force = key, title, False

    def finish_upload(self):
        task, self.upload = self.upload, None
        e = task.exception()
        if isinstance(e, OSError):
            self.lost(e)
        elif e:
            self.log(f"ошибка экрана: {type(e).__name__}: {e}")
            self.retry_at = time.monotonic() + 30  # a broken picture retries slowly, not never

    def last_upload(self):
        try:
            return SCREEN_STATE.read_text().strip()
        except OSError:
            return None

    async def _loop(self):
        media, notes = Media(), Notifications()
        try:
            await notes.start()
        except Exception as e:
            self.log(f"уведомления недоступны: {e}")
            notes = None
        loop = asyncio.get_running_loop()
        while True:
            self.connect()
            try:
                self.track = await media.current()
            except Exception:
                self.track = None
            if self.track and not self.track.playing:
                self.paused_since = self.paused_since or time.time()
            else:
                self.paused_since = None
            if notes:
                try:
                    fresh = [n for n in await notes.new() if self.wants_app(n.app)]
                except Exception:
                    fresh = []
                for n in fresh:
                    self.on_notice(n)

            if getattr(self.kb, "qmk", False):
                try:
                    self.text_tick()
                except (OSError, ValueError) as e:
                    self.lost(e)
                except Exception as e:  # must not end this loop: the screen would just go quiet
                    self.log(f"ошибка экрана: {type(e).__name__}: {e}")
                await asyncio.sleep(0.5)
                continue
            key, title, make = self.desired()
            if key != self.want:
                self.want, self.want_since = key, time.monotonic()
            urgent = key[0] == "notice"
            essential = key[0] in ("notice", "track")
            settled = urgent or time.monotonic() - self.want_since >= self.limits()["settle"]
            self.report_fullscreen()
            # the keyboard can't take live lighting during an upload, so games get neither
            self.held = self.cfg["hold_screen_in_games"] and in_fullscreen() and not self.force
            if self.upload and self.upload.done():
                self.finish_upload()
            if self.upload:
                # a long GIF must not hold back a new track: drop it unless it is nearly done
                left = self.progress[1] - self.progress[0] if self.progress else 0
                if (self.held or (key != self.uploading and settled)) and left > 8:
                    self.cancel.set()
            elif self.kb and not self.held and (key != self.shown or self.force) and settled \
                    and time.monotonic() >= self.retry_at and self.may_upload(urgent, essential):
                self.cancel.clear()
                self.uploading = key
                self.upload = loop.run_in_executor(None, self.show, key, title, make)
            await asyncio.sleep(0.5 if self.upload else 1)

    def report_fullscreen(self):
        """One line every 15 s during a game, to see from the log what the lighting really does."""
        now = time.monotonic()
        elapsed = now - self.report_at
        if elapsed < self.REPORT_EVERY:
            return
        cap, light = self.lights.capture.stats, self.lights.stats
        state = fullscreen_state()
        if in_fullscreen():
            small = self.lights.capture.small
            level = round(float(small.mean())) if small is not None else None
            self.log(f"игра (состояние {state}): подсветка {light['sent'] / elapsed:.1f} кадр/с, худший "
                     f"{light['worst_ms']} мс; захват {cap['frames'] / elapsed:.1f} кадр/с, ошибок "
                     f"{cap['errors']}, GDI {cap['gdi']}, яркость картинки {level}")
        cap.update(frames=0, errors=0, gdi=0)
        light.update(sent=0, worst_ms=0)
        self.report_at = now

    def wants_app(self, app):
        apps = self.cfg["notify_apps"]
        return not apps or any(a.lower() in app.lower() for a in apps)

    def on_notice(self, n):
        self.log(f"уведомление: {n.app}: {' | '.join(n.lines)[:70]}")
        if self.cfg["key_flash_on_notice"]:
            self.lights.flash(render.app_style(n.app)[1])
        if not self.cfg["screen_notifications"]:
            return
        active = self.notice and time.monotonic() < self.notice_until
        self.notice_more = self.notice_more + 1 if active else 0
        self.notice = n
        self.notice_until = time.monotonic() + self.cfg["notice_seconds"]

    # ------------------------------------------------------------ actions for the window

    def status(self):
        t = self.track
        return {
            "connected": bool(self.kb),
            "progress": self.progress,
            "preview": self.preview,
            "screen": i18n.tr(self.screen_title),
            "track": {"title": t.title, "artist": t.artist, "app": t.app, "playing": t.playing,
                      "counted": self.is_music(t)} if t else None,
            "uploads_hour": len([u for u in self.uploads if time.monotonic() - u < 3600]),
            "uploads_limit": self.limits()["uploads"],
            # real key colors for the window's keyboard picture (the screen effect can't be faked in JS)
            "light_preview": {i: "#%02x%02x%02x" % rgb for i, rgb in self.lights.preview.items()}
            if self.cfg["light_mode"] == "screen" else None,
            "capture": self.lights.capture.backend,
            "held": self.held,
            "gif_progress": self.gif_progress,
            "zones": self.lights.host_ok,
            "gif_message": self.gif_message,
            "firmware": ("qmk" if getattr(self.kb, "qmk", False) else "stock") if self.kb else None,
            "exclusive": self.lights.capture.exclusive,
            "logs": list(self.logs)[-60:],
        }

    def update(self, changes):
        changes = {k: v for k, v in changes.items() if k in DEFAULTS}
        self.cfg = {**self.cfg, **changes}
        self.save()
        if "language" in changes:
            i18n.set_language(self.cfg["language"])
            self.force = True  # redraw the idle screen (quote/date) in the new language
            self.shown = None
        if any(k.startswith("qmk_") for k in changes) and getattr(self.kb, "qmk", False) \
                and self.cfg["light_mode"] == "hardware":
            self.background(self.apply_qmk_effect)

    def apply_qmk_effect(self):
        c, kb = self.cfg, self.kb
        kb.effect(c["qmk_effect"], hex_rgb(c["qmk_color"]), round(c["qmk_brightness"] * 2.55),
                  round(c["qmk_speed"] * 2.55))
        # a save writes the keyboard's settings memory, so it waits for the sliders to stop moving
        if self.save_timer:
            self.save_timer.cancel()
        # only the keyboard's own effect may be saved: it is what wireless use comes back to
        self.save_timer = threading.Timer(3, lambda: self.cfg["light_mode"] == "hardware"
                                          and self.background(kb.save_lighting))
        self.save_timer.daemon = True
        self.save_timer.start()

    def set_palette(self, colors):
        self.update({"key_palette": colors})
        kb = self.kb
        if not getattr(kb, "qmk", False):
            return
        self.background(kb.set_palette, [hex_rgb(c) for c in colors])
        # painting goes key by key, and each save erases a flash sector
        if self.palette_timer:
            self.palette_timer.cancel()
        self.palette_timer = threading.Timer(2, lambda: self.background(self.save_palette, kb))
        self.palette_timer.daemon = True
        self.palette_timer.start()

    def save_palette(self, kb):
        if kb.save_palette():
            self.log("свои цвета сохранятся, когда GIF остановится (Fn+G)")
        else:
            self.log("свои цвета клавиш сохранены в клавиатуру")

    def refresh_screen(self):
        self.force = True

    def test_notice(self, app):
        self.on_notice(Notice(int(time.time()), app, [i18n.tr("Тестовое уведомление"), i18n.tr("Так будут выглядеть сообщения на экране клавиатуры")]))

    def sync_time(self):
        if self.kb:
            self.background(lambda: (self.kb.sync_time(), self.log("часы клавиатуры синхронизированы")))

    def apply_hardware(self):
        c = self.cfg
        self.update({"light_mode": "hardware"})
        if getattr(self.kb, "qmk", False):
            self.background(self.apply_qmk_effect)
        elif self.kb:
            rgb = None if c["hw_rainbow"] else hex_rgb(c["hw_color"])
            self.background(lambda: (self.kb.set_mode(c["hw_mode"], rgb, c["hw_brightness"], c["hw_speed"],
                                                      c["hw_direction"]), self.log("встроенный эффект применён")))

    def apply_keys(self, colors):
        self.update({"light_mode": "hardware", "custom_keys": colors})
        if self.kb and not getattr(self.kb, "qmk", False):
            rgb = {int(i): hex_rgb(c) for i, c in colors.items()}
            self.background(lambda: (self.kb.set_keys(rgb, self.cfg["hw_brightness"]),
                                     self.log("свои цвета клавиш сохранены в клавиатуру")))
