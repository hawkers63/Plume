"""v2.02 tests: chat colours and channel handling for /say, /zone, /frzone and
/group.

Offline and deterministic: no network, no Tesseract, invented player names
only ("PlayerOne", "Aaa Bbb").

Run from the project root:

    python -m unittest discover -s tests -v
"""

import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import plume  # noqa: E402
import plume_ocr  # noqa: E402
from tools import ocr_poc  # noqa: E402

try:
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover
    Image = None

needs_pillow = unittest.skipIf(Image is None, "Pillow is not installed")

BLUE = (118, 189, 255)  # ESO-style light-blue group text (about 209 degrees)
WHITE = (245, 245, 245)
CREAM = (222, 216, 190)


class TestChatColourWindows(unittest.TestCase):
    def test_group_window_is_narrow_and_opt_in(self):
        table = {name: window for name, _label, window in plume.CHAT_CHANNELS}
        self.assertEqual(table["group"], (209, 5))
        self.assertNotIn("group", plume.DEFAULT_CHAT_CHANNELS)
        self.assertEqual(plume.chat_hue_windows(["say", "zone"]), ())
        self.assertEqual(plume.chat_hue_windows(["say", "zone", "group"]),
                         ((209, 5),))

    def test_frzone_needs_no_extra_window_and_no_extra_channel(self):
        names = [name for name, _label, _window in plume.CHAT_CHANNELS]
        self.assertEqual(names, ["say", "zone", "links", "group"])
        self.assertEqual(plume.DEFAULT_CONFIG["capture_chat_channels"],
                         ["say", "zone"])

    def test_no_guild_officer_yell_or_whisper_window(self):
        for name, label, _window in plume.CHAT_CHANNELS:
            for word in ("guild", "officer", "yell", "whisper"):
                self.assertNotIn(word, (name + label).lower())

    @needs_pillow
    def test_multi_colour_render_keeps_each_channel_and_drops_scenery(self):
        img = Image.new("RGB", (200, 40), (28, 30, 34))
        draw = ImageDraw.Draw(img)
        draw.rectangle((10, 14, 12, 26), fill=WHITE)    # /say
        draw.rectangle((40, 14, 42, 26), fill=CREAM)    # /zone and /frzone
        draw.rectangle((70, 14, 72, 26), fill=BLUE)     # /group
        draw.rectangle((110, 2, 195, 38), fill=(235, 235, 232))  # scenery
        windows = plume.chat_hue_windows(["say", "zone", "group"])
        keyed = ocr_poc.colour_key(img, hue_windows=windows)
        self.assertEqual(keyed.getpixel((11, 20)), 0)
        self.assertEqual(keyed.getpixel((41, 20)), 0)
        self.assertEqual(keyed.getpixel((71, 20)), 0)
        self.assertEqual(keyed.getpixel((150, 20)), 255)

    @needs_pillow
    def test_group_text_is_ignored_unless_the_group_window_is_chosen(self):
        img = Image.new("RGB", (40, 40), (28, 30, 34))
        ImageDraw.Draw(img).rectangle((10, 14, 12, 26), fill=BLUE)
        self.assertEqual(ocr_poc.colour_key(img).getpixel((11, 20)), 255)
        keyed = ocr_poc.colour_key(
            img, hue_windows=plume.chat_hue_windows(["group"]))
        self.assertEqual(keyed.getpixel((11, 20)), 0)

    @needs_pillow
    def test_bright_blue_sky_far_from_dark_outline_is_suppressed(self):
        img = Image.new("RGB", (120, 40), (28, 30, 34))
        ImageDraw.Draw(img).rectangle((50, 2, 115, 38), fill=BLUE)
        keyed = ocr_poc.colour_key(
            img, hue_windows=plume.chat_hue_windows(["group"]))
        self.assertEqual(keyed.getpixel((85, 20)), 255)

    def test_outline_constants_unchanged(self):
        self.assertEqual(ocr_poc.KEY_OUTLINE_DARK_VALUE, 115)
        self.assertEqual(ocr_poc.KEY_OUTLINE_REACH_PX, 5)


class TestFrzoneLabels(unittest.TestCase):
    LABELS = (
        ("[Aaa Bbb] frzone: ", "Aaa Bbb"),
        ("[PlayerOne] Zone - French: ", "PlayerOne"),
        ("[PlayerOne] zone – Français: ", "PlayerOne"),
        ("[PlayerOne] fr7one: ", "PlayerOne"),
    )

    def test_parse_chat_label_variants(self):
        for label, sender in self.LABELS:
            parsed = plume.parse_chat_label(label)
            self.assertEqual(parsed.channel, "frzone", label)
            self.assertEqual(parsed.sender, sender, label)

    def test_bracketed_prefix_form(self):
        parsed = plume.parse_chat_label("[Zone - French] [PlayerOne]: ")
        self.assertEqual((parsed.sender, parsed.channel),
                         ("PlayerOne", "frzone"))

    def test_plain_zone_and_others_are_unchanged(self):
        self.assertEqual(plume.parse_chat_label("[PlayerOne] zone: ").channel, "zone")
        self.assertEqual(plume.parse_chat_label("[PlayerOne] 7onc: ").channel, "zone")
        self.assertEqual(plume.parse_chat_label("[PlayerOne] groupe: ").channel, "group")
        self.assertEqual(plume.parse_chat_label("[PlayerOne] says: ").channel, "say")

    def test_poc_and_fallback_splitters_stay_in_lockstep(self):
        samples = [label + "Salut tout le monde" for label, _s in self.LABELS]
        samples += ["[PlayerOne] zone: Salut", "[PlayerOne] groupe: Salut",
                    "[PlayerOne] says: Salut"]
        for line in samples:
            expected = ocr_poc.split_sender_label(line)
            got = ("", line)
            for pattern in plume._FALLBACK_LABEL_RES:
                match = pattern.match(line)
                if match:
                    got = (match.group(0), line[match.end():])
                    break
            self.assertEqual(got, expected, line)
            self.assertEqual(expected[1], "Salut tout le monde"
                             if "monde" in line else "Salut", line)

    def test_channel_and_sender_read_from_a_text_line(self):
        line = "[PlayerOne] frzone: Bonjour à tous"
        self.assertEqual(plume.chat_channel_of(line), "frzone")
        self.assertEqual(plume.chat_sender_of(line), "PlayerOne")

    def test_ocr_normalisation_keeps_frzone_label_and_diacritics(self):
        line = "[PlayerOne] frzone: C' est été génial |"
        out = plume_ocr.normalise_say_ocr_line(line)
        self.assertTrue(out.startswith("[PlayerOne] frzone:"), out)
        self.assertIn("C'est été génial", out)

    def test_split_chat_messages_handles_frzone(self):
        pairs = plume.split_chat_messages("[Aaa Bbb] frzone: Salut\nles amis")
        self.assertEqual(len(pairs), 1)
        self.assertEqual(pairs[0][1], "Salut les amis")


class TestBannerFramingAndAddressing(unittest.TestCase):
    def test_captions_per_channel(self):
        f = plume.format_banner_incoming_caption
        self.assertEqual(f("say", "PlayerOne"), "Say chat — PlayerOne said:")
        self.assertEqual(f("zone", "PlayerOne"), "Zone — PlayerOne said:")
        self.assertEqual(f("frzone", "PlayerOne"),
                         "French zone — PlayerOne said:")
        self.assertEqual(f("group", "PlayerOne"), "Group — PlayerOne said:")
        self.assertEqual(f("frzone", ""), "They said:")

    def test_header_and_prompt_guidance_for_frzone(self):
        self.assertEqual(plume.quick_reply_banner_header("frzone"),
                         "French zone chat — reply copied to clipboard")
        self.assertIn("Zone", plume.channel_prompt_guidance("frzone"))
        self.assertEqual(plume.channel_prompt_guidance("say"), "")

    def test_frzone_inherits_opt_in_at_name_addressing(self):
        for channel in ("zone", "frzone", "group"):
            self.assertEqual(
                plume.format_zone_addressed_reply(
                    "Salut !", "PlayerOne", channel=channel, enabled=True),
                "@PlayerOne Salut !", channel)
            self.assertEqual(
                plume.format_zone_addressed_reply(
                    "Salut !", "PlayerOne", channel=channel, enabled=False),
                "Salut !", channel)
        self.assertEqual(
            plume.format_zone_addressed_reply(
                "Salut !", "PlayerOne", channel="say", enabled=True),
            "Salut !")

    def test_addressing_respects_the_350_character_cap(self):
        reply = " ".join(["bonjour"] * 60)
        out = plume.format_zone_addressed_reply(
            reply, "PlayerOne", channel="frzone", enabled=True)
        self.assertLessEqual(len(out), plume.ESO_CHAT_MAX_CHARS)
        self.assertTrue(out.startswith("@PlayerOne bonjour"))

    def test_copy_time_formatter_addresses_frzone(self):
        out = plume.format_chat_reply_for_copy(
            "Salut !", channel="frzone", sender="PlayerOne",
            address_sender=True)
        self.assertEqual(out, "@PlayerOne Salut !")


class TestWatchGateFrozen(unittest.TestCase):
    EXPECTED = {
        "WATCH_GATE_MIN_LETTERS": 3,
        "WATCH_GATE_MIN_LONG_WORD": 3,
        "WATCH_GATE_REAL_RATIO_MIN_WORDS": 3,
        "WATCH_GATE_MIN_REAL_RATIO": 0.4,
        "WATCH_GATE_SINGLE_SIGNAL_FRENCH_RATIO": 0.5,
        "WATCH_GATE_MAX_SYMBOL_RATIO": 0.4,
        "WATCH_GATE_MAX_NOISY_SHARE": 0.3,
        "WATCH_GATE_ERRATIC_CASE_FLIPS": 2,
        "WATCH_GATE_MIN_WORD_CONF": 40,
        "WATCH_GATE_MAX_LOW_CONF_SHARE": 0.5,
        "WATCH_GATE_MAX_LINK_SHARE": 0.6,
        "WATCH_GATE_ADVERT_KEYWORDS": 3,
    }

    def test_all_twelve_constants_unchanged(self):
        self.assertEqual(len(self.EXPECTED), 12)
        for name, value in self.EXPECTED.items():
            self.assertEqual(getattr(plume, name), value, name)
        found = {n for n in dir(plume) if n.startswith("WATCH_GATE_")}
        self.assertEqual(found, set(self.EXPECTED))


class TestVersion(unittest.TestCase):
    def test_app_version(self):
        self.assertEqual(plume.APP_VERSION, "2.11")


if __name__ == "__main__":
    unittest.main()
