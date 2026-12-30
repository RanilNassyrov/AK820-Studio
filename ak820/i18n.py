"""Interface language: Russian (default, as upstream) or English.

Strings are keyed by their Russian source text (gettext style), so call sites
keep the original wording and tr() returns it unchanged unless the user picked
English in Settings. Dynamic messages (f-strings) are matched through
TEMPLATES, where {...} parts become wildcards.
"""
import re

_language = "ru"


def set_language(lang):
    global _language
    _language = lang if lang in ("ru", "en") else "ru"


def get_language():
    return _language


EN = {
    'Выход': 'Exit',
    'Выключено': 'Off',
    'Статичный': 'Static',
    'Зажигание при нажатии': 'Light on press',
    'Гашение при нажатии': 'Fade on press',
    'Мерцание': 'Glittering',
    'Звездопад': 'Starfall',
    'Разноцветный': 'Colourful',
    'Дыхание': 'Breathing',
    'Спектр': 'Spectrum',
    'Из центра': 'From centre',
    'Прокрутка': 'Scrolling',
    'Перекат': 'Rolling',
    'Вращение': 'Rotating',
    'Взрыв': 'Explode',
    'Запуск': 'Launch',
    'Рябь': 'Ripples',
    'Поток': 'Flowing',
    'Пульсация': 'Pulsating',
    'Наклон': 'Tilt',
    'Челнок': 'Shuttle',
    'Почта Windows': 'Windows Mail',
    'Почта': 'Mail',
    'Картинки (*.gif;*.png;*.jpg;*.jpeg;*.webp;*.bmp)': 'Pictures (*.gif;*.png;*.jpg;*.jpeg;*.webp;*.bmp)',
    'Картинки (*.png;*.jpg;*.jpeg;*.webp)': 'Pictures (*.png;*.jpg;*.jpeg;*.webp)',
    'Открыть': 'Open',
    'Эквалайзер': 'Equalizer',
    'Клавиши танцуют под звук компьютера': "Keys dance to your computer's sound",
    'Радужная волна': 'Rainbow wave',
    'Плавная радуга бежит по клавиатуре': 'A smooth rainbow runs across the keyboard',
    'Северное сияние': 'Aurora',
    'Переливы двух ваших цветов': 'Two of your colours blending into each other',
    'Плавное затухание и вспышка одним цветом': 'One colour slowly fading and flaring',
    'Реакция на нажатия': 'Reactive',
    'Нажатая клавиша вспыхивает, от неё расходится круг': 'A pressed key flashes and a ring spreads from it',
    'Цвета экрана': 'Screen colours',
    'Клавиши повторяют цвета того, что на мониторе': 'Keys mirror the colours on your monitor',
    'Встроенный эффект': 'Built-in effect',
    'Один из 20 эффектов самой клавиатуры': "One of the keyboard's own 20 effects",
    'прошивка: цвета по зонам ': 'firmware: zone colours ',
    'доступны': 'available',
    'недоступны, один цвет': 'unavailable, one colour',
    'Один цвет': 'One colour',
    'Свои цвета клавиш': 'Custom key colours',
    'Перелив всех клавиш': 'All keys shimmer',
    'Радуга слева направо': 'Rainbow left to right',
    'Радуга сверху вниз': 'Rainbow top to bottom',
    'Спираль': 'Spiral',
    'Капли': 'Drops',
    'Дождь': 'Rain',
    'Цифровой дождь': 'Digital rain',
    'Огонь': 'Fire',
    'Круги от нажатий': 'Press ripples',
    'Тепловая карта нажатий': 'Press heat map',
    'Буквы и модификаторы': 'Letters and modifiers',
    'клавиатура не ответила': 'keyboard did not respond',
    'Выключите GIF клавишами Fn+G и загрузите снова': 'Turn the GIF off with Fn+G and upload again',
    'игра в эксклюзивном полноэкранном режиме: экран недоступен, запасной эффект': 'game in exclusive fullscreen: screen unavailable, fallback effect',
    'экран снова доступен': 'screen available again',
    'Клавиатура подключена по Bluetooth — подключите USB-кабель': 'Keyboard connected via Bluetooth — connect the USB cable',
    'Клавиатура не найдена — подключите её USB-кабелем': 'Keyboard not found — connect it with the USB cable',
    'клавиатура подключена': 'keyboard connected',
    'часы клавиатуры синхронизированы': 'keyboard clock synced',
    'Загрузка GIF': 'Uploading GIF',
    'GIF загружена': 'GIF uploaded',
    'Часы клавиатуры': 'Keyboard clock',
    'Загрузка началась, не нажимайте Fn+G': 'Upload started, do not press Fn+G',
    'включается Fn+G': 'turn on with Fn+G',
    'Fn+G занят, назначьте Anim в VIA': 'Fn+G is taken, assign Anim in VIA',
    'свои цвета сохранятся, когда GIF остановится (Fn+G)': 'custom colours will save when the GIF stops (Fn+G)',
    'свои цвета клавиш сохранены в клавиатуру': 'custom key colours saved to keyboard',
    'Тестовое уведомление': 'Test notification',
    'Так будут выглядеть сообщения на экране клавиатуры': 'This is how messages will look on the keyboard screen',
    'встроенный эффект применён': 'built-in effect applied',
    'Цитата и дата': 'Quote and date',
    'Цитата, часы и дата': 'Quote, clock and date',
    'Матрица': 'Matrix',
    'Плазма': 'Plasma',
    'Звёзды': 'Stars',
    'Своя картинка': 'Your picture',
    'Понедельник': 'Monday',
    'Вторник': 'Tuesday',
    'Среда': 'Wednesday',
    'Четверг': 'Thursday',
    'Пятница': 'Friday',
    'Суббота': 'Saturday',
    'Воскресенье': 'Sunday',
    'января': 'January',
    'февраля': 'February',
    'марта': 'March',
    'апреля': 'April',
    'мая': 'May',
    'июня': 'June',
    'июля': 'July',
    'августа': 'August',
    'сентября': 'September',
    'октября': 'October',
    'ноября': 'November',
    'декабря': 'December',
    'Доброй ночи': 'Good night',
    'Доброе утро': 'Good morning',
    'Добрый день': 'Good afternoon',
    'Добрый вечер': 'Good evening',
}

TEMPLATES = {
    'ошибка подсветки: {type(e).__name__}: {e}': 'lighting error: {type(e).__name__}: {e}',
    'эквалайзер слушает: {self.audio.device}': 'equalizer listening: {self.audio.device}',
    'эквалайзер: нет доступа к звуку ({e}), повтор через 30 с': 'equalizer: no audio access ({e}), retry in 30 s',
    'неожиданный ответ клавиатуры: {reply[:4].hex()}': 'unexpected keyboard reply: {reply[:4].hex()}',
    'ошибка записи во флеш: код {reply[3]}': 'flash write error: code {reply[3]}',
    'проверка не прошла: {got:#010x} вместо {zlib.crc32(blob):#010x}': 'verification failed: {got:#010x} instead of {zlib.crc32(blob):#010x}',
    'захват экрана перезапущен: {type(e).__name__}: {e}': 'screen capture restarted: {type(e).__name__}: {e}',
    'ошибка: {e}': 'error: {e}',
    'клавиши приведены к надписям: {fixed}': 'keys matched to legends: {fixed}',
    'связь с клавиатурой потеряна ({e})': 'keyboard connection lost ({e})',
    'Уведомление: {n.app}': 'Notification: {n.app}',
    'Музыка: {t.title}': 'Music: {t.title}',
    'экран: {title}': 'screen: {title}',
    'загрузка GIF: {Path(path).name}': 'uploading GIF: {Path(path).name}',
    '{len(picked)} кадров, примерно {minutes} мин. Не нажимайте Fn+G': '{len(picked)} frames, about {minutes} min. Do not press Fn+G',
    'GIF на клавиатуре: {len(picked)} кадр. за {time.monotonic() - t:.0f} с, {key}': 'GIF on keyboard: {len(picked)} frames in {time.monotonic() - t:.0f} s, {key}',
    'Готово: {len(picked)} кадров, проверено. Включить: Fn+G': 'Done: {len(picked)} frames, verified. Turn on: Fn+G',
    'Загрузка не завершена, GIF неполная. {e}': 'Upload not finished, GIF incomplete. {e}',
    'GIF не загружена: {e}': 'GIF not uploaded: {e}',
    'экран: {title} — уже на клавиатуре, загрузка не нужна': 'screen: {title} — already on keyboard, no upload needed',
    'загрузка прервана через {time.monotonic() - t:.1f} с: есть экран новее': 'upload interrupted after {time.monotonic() - t:.1f} s: a newer screen exists',
    'экран обновлён за {time.monotonic() - t:.1f} с ({len(frames)} кадр.)': 'screen updated in {time.monotonic() - t:.1f} s ({len(frames)} frames)',
    'ошибка экрана: {type(e).__name__}: {e}': 'screen error: {type(e).__name__}: {e}',
    'уведомления недоступны: {e}': 'notifications unavailable: {e}',
    "игра (состояние {state}): подсветка {light['sent'] / elapsed:.1f} кадр/с, худший ": "game (state {state}): lighting {light['sent'] / elapsed:.1f} fps, worst ",
    "{light['worst_ms']} мс; захват {cap['frames'] / elapsed:.1f} кадр/с, ошибок ": "{light['worst_ms']} ms; capture {cap['frames'] / elapsed:.1f} fps, errors ",
    "{cap['errors']}, GDI {cap['gdi']}, яркость картинки {level}": "{cap['errors']}, GDI {cap['gdi']}, picture brightness {level}",
    "уведомление: {n.app}: {' | '.join(n.lines)[:70]}": "notification: {n.app}: {' | '.join(n.lines)[:70]}",
}

def _pattern(src):
    parts = re.split(r"\{[^{}]*\}", src)
    return re.compile("^" + "(.+?)".join(re.escape(p) for p in parts) + "$", re.S)


_PATTERNS = [(_pattern(src), dst) for src, dst in TEMPLATES.items()]


def tr(text):
    """Translate one user-visible string; Russian in, current language out."""
    if _language != "en" or not isinstance(text, str):
        return text
    if text in EN:
        return EN[text]
    for pattern, dst in _PATTERNS:
        m = pattern.match(text)
        if m:
            # fill {...} slots of the English template with captured values, in order
            values = iter(m.groups())
            return re.sub(r"\{[^{}]*\}", lambda _: tr(next(values)), dst)
    # known titles embedded in a longer line, e.g. "экран: Цитата и дата"
    for src in sorted(EN, key=len, reverse=True):
        if src in text:
            text = text.replace(src, EN[src])
    return text
