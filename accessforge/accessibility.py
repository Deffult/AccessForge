"""Reading settings, interface strings and the accessibility controls markup.

The page's behaviour lives in ``templates/lesson.js``; this module validates
settings, supplies English/Arabic interface text and builds the controls.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from html import escape
from importlib import resources

THEMES = ("auto", "light", "dark", "high-contrast", "cream", "blue-tint")
FONTS = ("default", "dyslexia", "serif")
FONT_SIZE_RANGE = (14, 32)
LINE_SPACING_RANGE = (1.2, 2.4)
LETTER_SPACING_RANGE = (0.0, 0.2)


class SettingsError(ValueError):
    """Raised for out-of-range or unknown reading settings."""


@dataclass(frozen=True)
class ReadingSettings:
    """Initial reading preferences baked into the generated page.

    Readers can still change every value in the page; their choice is
    remembered in the browser (``localStorage``) when the browser allows it.
    """

    theme: str = "auto"
    font_size: int = 18
    line_spacing: float = 1.7
    letter_spacing: float = 0.0
    font: str = "default"

    def __post_init__(self) -> None:
        if self.theme not in THEMES:
            raise SettingsError(f"theme must be one of: {', '.join(THEMES)}")
        if self.font not in FONTS:
            raise SettingsError(f"font must be one of: {', '.join(FONTS)}")
        if not FONT_SIZE_RANGE[0] <= self.font_size <= FONT_SIZE_RANGE[1]:
            raise SettingsError(
                f"font size must be between {FONT_SIZE_RANGE[0]} and {FONT_SIZE_RANGE[1]} px"
            )
        if not LINE_SPACING_RANGE[0] <= self.line_spacing <= LINE_SPACING_RANGE[1]:
            raise SettingsError(
                f"line spacing must be between {LINE_SPACING_RANGE[0]} and {LINE_SPACING_RANGE[1]}"
            )
        if not LETTER_SPACING_RANGE[0] <= self.letter_spacing <= LETTER_SPACING_RANGE[1]:
            raise SettingsError(
                f"letter spacing must be between {LETTER_SPACING_RANGE[0]} and {LETTER_SPACING_RANGE[1]} em"
            )


UI_STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "skip": "Skip to lesson",
        "settings": "Reading settings",
        "font_size": "Font size",
        "decrease": "Decrease font size",
        "increase": "Increase font size",
        "line_spacing": "Line spacing",
        "letter_spacing": "Letter spacing",
        "letter_hint": "Letter spacing is not applied to Arabic text, because it would break the joined letters.",
        "theme": "Theme",
        "theme_auto": "Automatic (follow system)",
        "theme_light": "Light",
        "theme_dark": "Dark",
        "theme_high-contrast": "High contrast",
        "font": "Font",
        "font_default": "Default",
        "font_dyslexia": "Dyslexia-friendly (if installed)",
        "font_serif": "Serif",
        "font_hint": "No font is bundled. This uses OpenDyslexic, Atkinson Hyperlegible, Lexend or Comic Sans if one is installed on this device, with wider letter and word spacing.",
        "focus_mode": "Focus mode (hide contents and term boxes)",
        "term_highlights": "Highlight glossary terms",
        "reset": "Reset to defaults",
        "contents": "Contents",
        "progress": "{n}% read",
        "progress_aria": "Reading progress",
        "part": "Part {i} of {n}",
        "prev": "Previous section",
        "next": "Next section",
        "key_terms": "Terms in this section",
        "glossary": "Glossary",
        "no_def": "No definition yet",
        "lookup": "Terms you may want to look up (no definition yet)",
        "minutes": "about {n} min read",
        "words": "{n} words",
        "complexity": "Reading difficulty (heuristic estimate)",
        "easy": "easy",
        "moderate": "moderate",
        "challenging": "challenging",
        "footer": "Generated offline by AccessForge. Difficulty ratings and term lists are rough heuristics, not a measure of understanding. Definitions shown come only from the student's glossary.",
        "noscript": "Reading settings need JavaScript. The lesson itself is readable without it.",
        "theme_cream": "Cream (soft paper)",
        "theme_blue-tint": "Pale blue",
        "tashkeel": "Show Arabic diacritics (tashkeel)",
        "tashkeel_on": "Diacritics shown",
        "tashkeel_off": "Diacritics hidden",
        "sentence_lines": "One sentence per line",
        "lines_on": "One sentence per line on",
        "lines_off": "One sentence per line off",
        "large_print": "Large print when printing",
        "print_on": "Large print on",
        "print_off": "Large print off",
        "listen": "Read aloud",
        "listen_pause": "Pause",
        "listen_resume": "Resume",
        "listen_stop": "Stop",
        "listen_speed": "Reading speed",
        "listen_hint": "Uses a voice already installed on your device. Nothing is sent over the network.",
        "listen_unavailable": "Read aloud is not available: this browser has no speech voices.",
        "listen_on": "Reading aloud",
        "listen_stopped": "Reading stopped",
        "ruler": "Reading ruler (dims everything except the lines near the pointer)",
        "ruler_on": "Reading ruler on",
        "ruler_off": "Reading ruler off",
        "code": "Code",
        "font_size_set": "Font size {n} pixels",
        "line_spacing_set": "Line spacing {n}",
        "letter_spacing_set": "Letter spacing {n} em",
        "theme_set": "Theme changed",
        "font_set": "Font changed",
        "focus_on": "Focus mode on",
        "focus_off": "Focus mode off",
        "terms_on": "Term highlights on",
        "terms_off": "Term highlights off",
        "reset_done": "Settings reset to defaults",
        "font_in_use": "Using the installed font {name} with wider spacing",
        "font_fallback": "No dyslexia-oriented font is installed on this device; using a fallback font with wider spacing",
    },
    "ar": {
        "skip": "انتقل إلى الدرس",
        "settings": "إعدادات القراءة",
        "font_size": "حجم الخط",
        "decrease": "تصغير الخط",
        "increase": "تكبير الخط",
        "line_spacing": "تباعد الأسطر",
        "letter_spacing": "تباعد الحروف",
        "letter_hint": "لا يُطبَّق تباعد الحروف على النص العربي لأنه يفكّ اتصال الحروف.",
        "theme": "السمة",
        "theme_auto": "تلقائي (حسب النظام)",
        "theme_light": "فاتحة",
        "theme_dark": "داكنة",
        "theme_high-contrast": "تباين عالٍ",
        "font": "الخط",
        "font_default": "الافتراضي",
        "font_dyslexia": "ملائم لعسر القراءة (إن كان مثبّتًا)",
        "font_serif": "ذو زوائد",
        "font_hint": "لا يتضمن البرنامج أي خط. يستخدم هذا الخيار OpenDyslexic أو Atkinson Hyperlegible أو Lexend أو Comic Sans إن كان أحدها مثبّتًا على الجهاز، مع زيادة التباعد بين الكلمات.",
        "focus_mode": "وضع التركيز (إخفاء المحتويات ومربعات المصطلحات)",
        "term_highlights": "تمييز مصطلحات المسرد",
        "reset": "إعادة الضبط",
        "contents": "المحتويات",
        "progress": "تمت قراءة {n}%",
        "progress_aria": "تقدّم القراءة",
        "part": "الجزء {i} من {n}",
        "prev": "القسم السابق",
        "next": "القسم التالي",
        "key_terms": "مصطلحات هذا القسم",
        "glossary": "مسرد المصطلحات",
        "no_def": "لا يوجد تعريف بعد",
        "lookup": "مصطلحات قد ترغب في البحث عنها (بلا تعريف بعد)",
        "minutes": "حوالي {n} دقيقة للقراءة",
        "words": "{n} كلمة",
        "complexity": "صعوبة القراءة (تقدير تقريبي)",
        "easy": "سهلة",
        "moderate": "متوسطة",
        "challenging": "صعبة",
        "footer": "أُنشئت هذه الصفحة دون اتصال بالإنترنت بواسطة AccessForge. تقديرات الصعوبة وقوائم المصطلحات استدلالية تقريبية وليست قياسًا للفهم. التعريفات المعروضة مصدرها مسرد الطالب فقط.",
        "noscript": "إعدادات القراءة تحتاج إلى JavaScript، لكن الدرس نفسه مقروء بدونه.",
        "theme_cream": "كريمية (ورق ناعم)",
        "theme_blue-tint": "أزرق فاتح",
        "tashkeel": "إظهار التشكيل",
        "tashkeel_on": "التشكيل ظاهر",
        "tashkeel_off": "التشكيل مخفي",
        "sentence_lines": "جملة واحدة في كل سطر",
        "lines_on": "جملة في كل سطر مفعّل",
        "lines_off": "جملة في كل سطر متوقف",
        "large_print": "طباعة بخط كبير",
        "print_on": "الطباعة الكبيرة مفعّلة",
        "print_off": "الطباعة الكبيرة متوقفة",
        "listen": "استمع للدرس",
        "listen_pause": "إيقاف مؤقت",
        "listen_resume": "متابعة",
        "listen_stop": "إيقاف",
        "listen_speed": "سرعة القراءة",
        "listen_hint": "يستخدم صوتًا مثبّتًا على جهازك مسبقًا. لا يُرسل أي شيء عبر الشبكة.",
        "listen_unavailable": "القراءة الصوتية غير متاحة: لا توجد أصوات نطق في هذا المتصفح.",
        "listen_on": "بدأت القراءة الصوتية",
        "listen_stopped": "توقفت القراءة",
        "ruler": "مسطرة القراءة (تعتيم كل شيء عدا الأسطر القريبة من المؤشر)",
        "ruler_on": "مسطرة القراءة مفعّلة",
        "ruler_off": "مسطرة القراءة متوقفة",
        "code": "شيفرة",
        "font_size_set": "حجم الخط {n} بكسل",
        "line_spacing_set": "تباعد الأسطر {n}",
        "letter_spacing_set": "تباعد الحروف {n}",
        "theme_set": "تم تغيير السمة",
        "font_set": "تم تغيير الخط",
        "focus_on": "وضع التركيز مفعّل",
        "focus_off": "وضع التركيز متوقف",
        "terms_on": "تمييز المصطلحات مفعّل",
        "terms_off": "تمييز المصطلحات متوقف",
        "reset_done": "أُعيدت الإعدادات الافتراضية",
        "font_in_use": "يُستخدم الخط المثبّت {name} مع زيادة التباعد",
        "font_fallback": "لا يوجد خط مخصص لعسر القراءة على هذا الجهاز؛ يُستخدم خط بديل مع زيادة التباعد",
    },
}

_JS_STRING_KEYS = (
    "progress", "font_size_set", "line_spacing_set", "letter_spacing_set", "theme_set",
    "font_set", "focus_on", "focus_off", "terms_on", "terms_off", "reset_done",
    "font_in_use", "font_fallback", "listen", "listen_pause", "listen_resume", "listen_stop",
    "listen_unavailable", "listen_on", "listen_stopped", "ruler_on", "ruler_off",
    "tashkeel_on", "tashkeel_off", "lines_on", "lines_off", "print_on", "print_off",
)


def ui_strings(language: str) -> dict[str, str]:
    """Interface text for ``"ar"``; any other value gives English."""
    return UI_STRINGS["ar" if language == "ar" else "en"]


def load_asset(name: str) -> str:
    """Read a bundled template/asset file from ``accessforge/templates``."""
    return (resources.files("accessforge") / "templates" / name).read_text(encoding="utf-8")


def settings_css(settings: ReadingSettings) -> str:
    """CSS variables for the initial settings (JS overrides them at run time)."""
    return (
        f":root {{ --fs: {settings.font_size}px; --lh: {settings.line_spacing}; "
        f"--ls: {settings.letter_spacing}em; }}"
    )


def config_json(settings: ReadingSettings, language: str) -> str:
    """JSON for the ``#af-config`` block, safe to embed inside a script tag."""
    strings = ui_strings(language)
    payload = {
        "defaults": {
            "theme": settings.theme,
            "fontSize": settings.font_size,
            "lineSpacing": settings.line_spacing,
            "letterSpacing": settings.letter_spacing,
            "font": settings.font,
            "focus": False,
            "terms": True,
            "ruler": False,
            "rate": 1.0,
            "tashkeel": True,
            "lines": False,
            "largePrint": False,
        },
        "limits": {
            "fontSize": list(FONT_SIZE_RANGE),
            "lineSpacing": list(LINE_SPACING_RANGE),
            "letterSpacing": list(LETTER_SPACING_RANGE),
        },
        "strings": {key: strings[key] for key in _JS_STRING_KEYS},
    }
    text = json.dumps(payload, ensure_ascii=False)
    return text.replace("</", "<\\/").replace("<!--", "<\\!--")


def render_controls(language: str, settings: ReadingSettings) -> str:
    """HTML for the reading-settings disclosure panel.

    All controls are native form elements (range, select, checkbox, button),
    so they are keyboard accessible and announced correctly by screen readers.
    """
    s = {k: escape(v) for k, v in ui_strings(language).items()}
    lo_fs, hi_fs = FONT_SIZE_RANGE
    lo_lh, hi_lh = LINE_SPACING_RANGE
    lo_ls, hi_ls = LETTER_SPACING_RANGE

    def option(value: str, label_key: str, current: str) -> str:
        selected = " selected" if value == current else ""
        return f'<option value="{value}"{selected}>{s[label_key]}</option>'

    tashkeel = (
        f'<label class="check"><input type="checkbox" id="af-tashkeel" checked> <span>{s["tashkeel"]}</span></label>\n'
        if language == "ar" else ""
    )
    themes = "".join(option(t, f"theme_{t}", settings.theme) for t in THEMES)
    fonts = "".join(option(f, f"font_{f}", settings.font) for f in FONTS)
    return f"""<div class="toolbar">
<button type="button" id="af-settings-toggle" class="btn" aria-expanded="false" aria-controls="af-settings" hidden>{s['settings']}</button>
<button type="button" id="af-listen" class="btn" hidden>{s['listen']}</button>
<button type="button" id="af-listen-stop" class="btn" hidden>{s['listen_stop']}</button>
</div>
<div id="af-settings" class="settings" role="group" aria-labelledby="af-settings-title" hidden>
<h2 id="af-settings-title" class="visually-hidden">{s['settings']}</h2>
<div class="field">
<label for="af-font-size">{s['font_size']}</label>
<div class="field-row">
<button type="button" class="btn" id="af-font-dec" aria-label="{s['decrease']}">A&#x2212;</button>
<input type="range" id="af-font-size" min="{lo_fs}" max="{hi_fs}" step="1" value="{settings.font_size}">
<button type="button" class="btn" id="af-font-inc" aria-label="{s['increase']}">A+</button>
<output id="af-font-size-out" for="af-font-size" dir="ltr">{settings.font_size} px</output>
</div>
</div>
<div class="field">
<label for="af-line-spacing">{s['line_spacing']}</label>
<div class="field-row">
<input type="range" id="af-line-spacing" min="{lo_lh}" max="{hi_lh}" step="0.1" value="{settings.line_spacing}">
<output id="af-line-spacing-out" for="af-line-spacing" dir="ltr">{settings.line_spacing:.1f}</output>
</div>
</div>
<div class="field">
<label for="af-letter-spacing">{s['letter_spacing']}</label>
<div class="field-row">
<input type="range" id="af-letter-spacing" min="{lo_ls}" max="{hi_ls}" step="0.01" value="{settings.letter_spacing}" aria-describedby="af-letter-hint">
<output id="af-letter-spacing-out" for="af-letter-spacing" dir="ltr">{settings.letter_spacing:.2f} em</output>
</div>
<p id="af-letter-hint" class="hint">{s['letter_hint']}</p>
</div>
<div class="field">
<label for="af-theme">{s['theme']}</label>
<select id="af-theme">{themes}</select>
</div>
<div class="field">
<label for="af-font">{s['font']}</label>
<select id="af-font" aria-describedby="af-font-hint">{fonts}</select>
<p id="af-font-hint" class="hint">{s['font_hint']}</p>
</div>
<div class="field" id="af-listen-field" hidden>
<label for="af-rate">{s['listen_speed']}</label>
<div class="field-row">
<input type="range" id="af-rate" min="0.6" max="1.5" step="0.1" value="1" aria-describedby="af-listen-hint">
<output id="af-rate-out" for="af-rate" dir="ltr">1.0x</output>
</div>
<p id="af-listen-hint" class="hint">{s['listen_hint']}</p>
</div>
<div class="field">
<label class="check"><input type="checkbox" id="af-focus"> <span>{s['focus_mode']}</span></label>
<label class="check"><input type="checkbox" id="af-terms" checked> <span>{s['term_highlights']}</span></label>
<label class="check"><input type="checkbox" id="af-ruler"> <span>{s['ruler']}</span></label>
<label class="check"><input type="checkbox" id="af-lines"> <span>{s['sentence_lines']}</span></label>
{tashkeel}<label class="check"><input type="checkbox" id="af-print"> <span>{s['large_print']}</span></label>
<button type="button" class="btn" id="af-reset">{s['reset']}</button>
</div>
</div>
<p id="af-status" class="visually-hidden" role="status" aria-live="polite"></p>"""


def settings_dict(settings: ReadingSettings) -> dict[str, object]:
    """Settings as a plain dict (used in the JSON metadata)."""
    return asdict(settings)
