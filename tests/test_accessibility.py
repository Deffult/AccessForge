import json
import re
import unittest
from html.parser import HTMLParser

from accessforge.accessibility import (
    FONTS, THEMES, UI_STRINGS, ReadingSettings, SettingsError, config_json, load_asset,
    render_controls, settings_css, ui_strings,
)


class Collect(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


def parse(html):
    c = Collect()
    c.feed(html)
    return c.tags


class SettingsTests(unittest.TestCase):
    def test_defaults_valid(self):
        s = ReadingSettings()
        self.assertEqual((s.theme, s.font, s.font_size), ("auto", "default", 18))

    def test_invalid_values_rejected(self):
        bad = [
            dict(theme="neon"), dict(font="comic"), dict(font_size=13), dict(font_size=33),
            dict(line_spacing=1.0), dict(line_spacing=3.0), dict(letter_spacing=-0.1),
            dict(letter_spacing=0.5),
        ]
        for kwargs in bad:
            with self.subTest(**kwargs):
                with self.assertRaises(SettingsError):
                    ReadingSettings(**kwargs)

    def test_all_themes_and_fonts_accepted(self):
        for t in THEMES:
            for f in FONTS:
                ReadingSettings(theme=t, font=f)

    def test_settings_css(self):
        css = settings_css(ReadingSettings(font_size=22, line_spacing=2.0, letter_spacing=0.05))
        self.assertIn("--fs: 22px", css)
        self.assertIn("--lh: 2.0", css)
        self.assertIn("--ls: 0.05em", css)


class StringsTests(unittest.TestCase):
    def test_languages_have_identical_keys(self):
        self.assertEqual(set(UI_STRINGS["en"]), set(UI_STRINGS["ar"]))

    def test_arabic_strings_are_arabic(self):
        for key in ("settings", "contents", "font_size", "reset"):
            self.assertTrue(any("؀" <= c <= "ۿ" for c in UI_STRINGS["ar"][key]), key)

    def test_unknown_language_falls_back_to_english(self):
        self.assertIs(ui_strings("fr"), UI_STRINGS["en"])

    def test_placeholders_match(self):
        for key, en in UI_STRINGS["en"].items():
            self.assertEqual(sorted(re.findall(r"\{\w+\}", en)),
                             sorted(re.findall(r"\{\w+\}", UI_STRINGS["ar"][key])), key)


class ControlsTests(unittest.TestCase):
    def setUp(self):
        self.html = render_controls("en", ReadingSettings())
        self.tags = parse(self.html)

    def ids(self):
        return {a["id"]: (t, a) for t, a in self.tags if "id" in a}

    def test_every_form_control_has_a_label(self):
        labelled = {a["for"] for t, a in self.tags if t == "label" and "for" in a}
        wrapped = set(re.findall(r'<label[^>]*>\s*<input[^>]*id="([^"]+)"', self.html))
        for ident, (tag, _attrs) in self.ids().items():
            if tag in ("input", "select"):
                self.assertTrue(ident in labelled or ident in wrapped, ident)
        icon_buttons = [a for t, a in self.tags if t == "button" and a.get("id") in ("af-font-dec", "af-font-inc")]
        self.assertEqual(len(icon_buttons), 2)
        self.assertTrue(all("aria-label" in a for a in icon_buttons))

    def test_native_keyboard_accessible_elements_only(self):
        tags = {t for t, _ in self.tags}
        self.assertTrue({"button", "input", "select", "label"} <= tags)
        for t, a in self.tags:
            self.assertNotIn("tabindex", a, "native controls need no tabindex")
            self.assertFalse(any(k.startswith("on") for k in a), "no inline handlers")
            self.assertNotEqual(a.get("role"), "button")

    def test_disclosure_wiring(self):
        ids = self.ids()
        toggle = ids["af-settings-toggle"][1]
        self.assertEqual(toggle["aria-controls"], "af-settings")
        self.assertEqual(toggle["aria-expanded"], "false")
        self.assertIn("hidden", ids["af-settings"][1])  # hidden until JS enables it

    def test_range_limits_and_initial_values(self):
        html = render_controls("en", ReadingSettings(font_size=24, line_spacing=2.0))
        ids = {a["id"]: a for t, a in parse(html) if "id" in a}
        self.assertEqual((ids["af-font-size"]["min"], ids["af-font-size"]["max"], ids["af-font-size"]["value"]),
                         ("14", "32", "24"))
        self.assertEqual(ids["af-line-spacing"]["value"], "2.0")

    def test_selected_theme_and_status_region(self):
        html = render_controls("en", ReadingSettings(theme="dark", font="dyslexia"))
        self.assertIn('<option value="dark" selected>', html)
        self.assertIn('<option value="dyslexia" selected>', html)
        self.assertIn('role="status"', html)
        self.assertIn('aria-live="polite"', html)

    def test_arabic_controls(self):
        html = render_controls("ar", ReadingSettings())
        self.assertIn("حجم الخط", html)
        self.assertIn("إعدادات القراءة", html)


class ConfigAndAssetsTests(unittest.TestCase):
    def test_config_json_safe_for_script_tag(self):
        text = config_json(ReadingSettings(), "ar")
        self.assertNotIn("</", text)
        data = json.loads(text.replace("<\\/", "</"))
        self.assertEqual(data["defaults"]["fontSize"], 18)
        self.assertEqual(data["limits"]["fontSize"], [14, 32])
        self.assertIn("{n}", data["strings"]["progress"])

    def test_assets_load_and_are_offline(self):
        css, js, html = load_asset("lesson.css"), load_asset("lesson.js"), load_asset("lesson.html")
        for name, text in (("css", css), ("js", js), ("html", html)):
            self.assertNotRegex(text, r"https?://", name)
        self.assertNotIn("@import", css)
        for word in ("fetch(", "XMLHttpRequest", "WebSocket", "sendBeacon", "eval("):
            self.assertNotIn(word, js)

    def test_css_has_focus_reduced_motion_and_responsive_rules(self):
        css = load_asset("lesson.css")
        for needle in (":focus-visible", "prefers-reduced-motion", "min-width: 62em", "high-contrast",
                       'data-font="dyslexia"', ":lang(ar)", "@media print"):
            self.assertIn(needle, css)


if __name__ == "__main__":
    unittest.main()
