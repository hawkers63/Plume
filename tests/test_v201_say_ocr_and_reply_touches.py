# Copyright (c) 2026 Mark Hawksworth. All rights reserved.
# Not to be copied or altered without express permission. See LICENSE.
"""v2.01 tests: ESO 'Say' chat OCR preprocessing & deterministic post-OCR
normalisation, streamlined clipboard-only Say instant-reply flow on
QuickReplyBanner, opt-in copy-time lowercase reply toggle, and opt-in
pre-selected ESO-safe ASCII emoticon auto-append.

Offline and deterministic: no network, no real Tesseract calls, temp folders
only, invented player names only ("PlayerOne", "Aaa Bbb", "Brindle").

Run from the project root:

    python -m unittest discover -s tests -v
"""

import json
import pathlib
import sys
import tempfile
import threading
import types
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import plume  # noqa: E402
import plume_ocr  # noqa: E402
from tools import ocr_poc  # noqa: E402

try:
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover - Pillow is optional
    Image = ImageDraw = None

needs_pillow = unittest.skipIf(Image is None, "Pillow is not installed")
GUI = unittest.skipUnless(plume.GUI_AVAILABLE, "needs the app classes")


# --- 1. ESO 'Say' OCR preprocessing -----------------------------------------

class TestSayOcrPreprocessingV201(unittest.TestCase):
    @needs_pillow
    def test_dark_outline_halo_keeps_say_strokes_and_drops_bright_scenery(self):
        # Dark semi-transparent chat backdrop with thin white 'Say' text
        # strokes on the left and a large bright pale scenery patch on the
        # right (far from any dark outline).
        img = Image.new("RGB", (120, 40), (28, 30, 34))
        draw = ImageDraw.Draw(img)
        # Thin white text stroke (2 px wide, adjacent to dark backdrop)
        draw.rectangle((10, 14, 12, 26), fill=(245, 245, 245))
        # Large bright pale scenery patch (40x36 px, no dark outline inside)
        draw.rectangle((65, 2, 115, 38), fill=(235, 235, 232))

        keyed = ocr_poc.apply_pipeline(img, "key-x3")
        self.assertEqual(keyed.size, (360, 120))
        self.assertEqual(keyed.tobytes(), plume_ocr.preprocess(img).tobytes())
        # Thin white stroke (x=11 -> 33, y=20 -> 60) is kept as black text (0).
        self.assertEqual(keyed.getpixel((33, 60)), 0)
        # Centre of large bright scenery patch (x=90 -> 270, y=20 -> 60) is
        # suppressed to white background (255).
        self.assertEqual(keyed.getpixel((270, 60)), 255)

    @needs_pillow
    def test_colour_key_preserves_flat_no_dark_images_and_hue_windows(self):
        # Solid gold patch with no dark background: halo check must skip so
        # synthetic and coloured-channel tests keep working cleanly.
        gold = Image.new("RGB", (12, 12), (205, 198, 112))
        windows = plume.chat_hue_windows(["say", "zone", "links"])
        mask = ocr_poc.colour_key(gold, hue_windows=windows)
        self.assertEqual(mask.getpixel((6, 6)), 0)


# --- 2. Deterministic post-OCR 'Say' character & label normalisation --------

class TestSayOcrNormalisationV201(unittest.TestCase):
    def test_pipe_exclamation_mark_normalised_in_message_body(self):
        self.assertEqual(
            plume_ocr.normalise_say_ocr_line(
                "[PlayerOne] says: ah, voyageuse, bonjour |"
            ),
            "[PlayerOne] says: ah, voyageuse, bonjour !",
        )
        self.assertEqual(
            plume_ocr.normalise_say_ocr_line(
                "[PlayerOne] says: pas de souci | heureuse de te voir |"
            ),
            "[PlayerOne] says: pas de souci ! heureuse de te voir !",
        )
        # Standalone pipe noise lines are still dropped by tidy_reading.
        self.assertEqual(
            plume_ocr.tidy_reading("[PlayerOne] says: salut\n|\nça va ?"),
            "[PlayerOne] says: salut\nça va ?",
        )

    def test_french_elision_apostrophes_and_nfc_diacritics(self):
        # Broken apostrophe spacing and stray accent-mark apostrophes.
        self.assertEqual(
            plume_ocr.normalise_say_ocr_line(
                "[PlayerOne] says: C' est juste un message d' essai"
            ),
            "[PlayerOne] says: C'est juste un message d'essai",
        )
        self.assertEqual(
            plume_ocr.normalise_say_ocr_line(
                "J' ai vu qu' on n' y était pas encore aujourd' hui"
            ),
            "J'ai vu qu'on n'y était pas encore aujourd'hui",
        )
        self.assertEqual(
            plume_ocr.normalise_say_ocr_line(
                "[PlayerOne] says: merci pour |'aide et c´est super !"
            ),
            "[PlayerOne] says: merci pour l'aide et c'est super !",
        )
        # Combining NFD diacritics fold cleanly to NFC.
        nfd = "[PlayerOne] says: de\u0301ja\u0300 la\u0300 ? c\u0327a marche"
        self.assertEqual(
            plume_ocr.normalise_say_ocr_line(nfd),
            "[PlayerOne] says: déjà là ? ça marche",
        )

    def test_impossible_interjection_accents_and_digit_confusions(self):
        self.assertEqual(
            plume_ocr.normalise_say_ocr_line("[PlayerOne] says: Àh ok, Âh bon !"),
            "[PlayerOne] says: Ah ok, Ah bon !",
        )
        self.assertEqual(
            plume_ocr.normalise_say_ocr_line("Ôh merci, À bientôt !"),
            "Oh merci, À bientôt !",
        )
        self.assertEqual(
            plume_ocr.normalise_say_ocr_line(
                "[PlayerOne] says: B0njour ! |l est là, c'e5t pa5 grave, merc1 b1en"
            ),
            "[PlayerOne] says: Bonjour ! Il est là, c'est pas grave, merci bien",
        )
        self.assertEqual(
            plume_ocr.normalise_say_ocr_line(
                "[PlayerOne] says: 1l faut aller au d0njon à 20h30 pour 3 potions"
            ),
            "[PlayerOne] says: Il faut aller au donjon à 20h30 pour 3 potions",
        )
        # Fused symbol-junk prefix stripped; normal dialogue dash preserved.
        self.assertEqual(
            plume_ocr.normalise_say_ocr_line("-_et il n'y avait r1en"),
            "et il n'y avait rien",
        )
        self.assertEqual(
            plume_ocr.normalise_say_ocr_line("- Bonjour tout le monde !"),
            "- Bonjour tout le monde !",
        )

    def test_says_and_dit_sender_boundary_cleanup_and_channel_parsing(self):
        cases = (
            ("[PlayerOne]says: Bonjour !", "[PlayerOne] says: Bonjour !", "PlayerOne"),
            ("[PlayerOne] savs: Salut !", "[PlayerOne] says: Salut !", "PlayerOne"),
            ("[PlayerOne] 5ays: Salut !", "[PlayerOne] says: Salut !", "PlayerOne"),
            ("[PlayerOne] say5: Salut !", "[PlayerOne] says: Salut !", "PlayerOne"),
            ("[Aaa Bbb] d1t: Salut !", "[Aaa Bbb] dit: Salut !", "Aaa Bbb"),
            ("[Aaa Bbb] dlt: Bonsoir !", "[Aaa Bbb] dit: Bonsoir !", "Aaa Bbb"),
            ("[PlayerOne] say: Salut !", "[PlayerOne] says: Salut !", "PlayerOne"),
        )
        for raw, expected, sender in cases:
            with self.subTest(raw=raw):
                normalised = plume_ocr.normalise_say_ocr_line(raw)
                self.assertEqual(normalised, expected)
                self.assertEqual(plume.chat_channel_of(raw), "say")
                self.assertEqual(plume.chat_sender_of(raw), sender)
                self.assertEqual(plume.chat_channel_of(normalised), "say")
                self.assertEqual(plume.chat_sender_of(normalised), sender)
                # Fallback regexes agree with ocr_poc.split_sender_label.
                matched = any(p.match(raw) for p in plume._FALLBACK_LABEL_RES)
                self.assertTrue(matched, raw)

    def test_zone_group_guild_officer_and_clean_lines_preserved(self):
        for line in (
            "[PlayerOne] zone: Quelqu'un pour le dolmen ?",
            "[Aaa Bbb] groupe: On part au boss dans 2 min",
            "[Brindle] guilde 2: Bonsoir tout le monde !",
            "[PlayerOne] officer: Réunion à 20h30",
        ):
            with self.subTest(line=line):
                self.assertEqual(plume_ocr.normalise_say_ocr_line(line), line)

    def test_normalise_say_ocr_text_handles_multiline_and_non_strings(self):
        raw = "[PlayerOne]savs: C' est super |\n-_et merc1 !"
        self.assertEqual(
            plume_ocr.normalise_say_ocr_text(raw),
            "[PlayerOne] says: C'est super !\net merci !",
        )
        self.assertEqual(plume_ocr.normalise_say_ocr_text(None), "")
        self.assertEqual(plume_ocr.normalise_say_ocr_line(None), "")


# --- 3. WATCH_GATE_* guardrail (must remain frozen) -------------------------

class TestWatchGateUnchangedV201(unittest.TestCase):
    def test_watch_gate_constants_are_untouched(self):
        expected = {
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
        for name, value in expected.items():
            self.assertEqual(getattr(plume, name), value, name)


# --- 4. Copy-time lowercase & pre-selected ASCII emoticon helpers -----------

class TestCopyTimeReplyTouchesV201(unittest.TestCase):
    def test_lowercase_handles_french_diacritics_and_preserves_emoticons_and_sender(self):
        self.assertEqual(
            plume.lowercase_chat_reply("Évidemment, À bientôt ! ÇA MARCHE."),
            "évidemment, à bientôt ! ça marche.",
        )
        # Preserves standalone ASCII emoticons already inside the reply.
        self.assertEqual(
            plume.lowercase_chat_reply("Haha trop drôle ! xD"),
            "haha trop drôle ! xD",
        )
        self.assertEqual(
            plume.lowercase_chat_reply("Super nouvelle :D ! À plus :P"),
            "super nouvelle :D ! à plus :P",
        )
        self.assertEqual(
            plume.lowercase_chat_reply("Oh non :O B)"),
            "oh non :O B)",
        )
        # Preserves leading @Sender casing.
        self.assertEqual(
            plume.lowercase_chat_reply("@PlayerOne Évidemment, merci ! xD"),
            "@PlayerOne évidemment, merci ! xD",
        )
        self.assertEqual(
            plume.lowercase_chat_reply(
                "@Aaa Bbb C'est parfait !", preserve_prefix="@Aaa Bbb"
            ),
            "@Aaa Bbb c'est parfait !",
        )
        self.assertEqual(plume.lowercase_chat_reply(""), "")
        self.assertEqual(plume.lowercase_chat_reply(None), "")

    def test_emoticon_catalogue_is_pure_ascii_and_includes_key_entries(self):
        self.assertEqual(plume.CHAT_REPLY_EMOTICONS[0], "")
        for token in (":)", ":D", ";)", ":p", "xD", "<3", "^^", "^_^", "o/"):
            self.assertIn(token, plume.CHAT_REPLY_EMOTICONS)
        for raw, label in plume.CHAT_REPLY_EMOTICON_CATALOGUE:
            self.assertTrue(raw.isascii(), repr(raw))
            self.assertEqual(plume.coerce_chat_reply_emoticon(raw), raw)
            self.assertEqual(plume.coerce_chat_reply_emoticon(label), raw)
            self.assertEqual(plume.chat_reply_emoticon_display(raw), label)
        for bad in ("None", "none", "", "  ", None, 42, "😀", "invalid", "xDD"):
            self.assertEqual(plume.coerce_chat_reply_emoticon(bad), "", repr(bad))

    def test_append_emoticon_and_duplicate_guard(self):
        # Default / off leaves reply untouched.
        self.assertEqual(
            plume.append_chat_reply_emoticon("C'est sympa de te revoir ici.", ""),
            "C'est sympa de te revoir ici.",
        )
        for emote in (":)", ":p", "xD"):
            self.assertEqual(
                plume.append_chat_reply_emoticon("On y va !", emote),
                "On y va ! " + emote,
            )
        # Duplicate guard: never double-appends when reply already ends with an emoticon.
        for already in (
            "Salut ! :)",
            "Super :D",
            "Haha xD",
            "À plus ;)",
            "Petit malin :p",
            "Oh :O",
            "Merci <3",
            "Coucou o/",
            "Super ^_^",
        ):
            with self.subTest(already=already):
                self.assertTrue(plume.reply_ends_with_emoticon(already))
                self.assertEqual(
                    plume.append_chat_reply_emoticon(already, "xD"), already
                )
        # Times like 20:00 are not mistaken for emoticons.
        self.assertFalse(plume.reply_ends_with_emoticon("Rendez-vous à 20:00"))
        self.assertEqual(
            plume.append_chat_reply_emoticon("Rendez-vous à 20:00", ":)"),
            "Rendez-vous à 20:00 :)",
        )

    def test_format_chat_reply_for_copy_composes_lowercase_emoticon_and_sender(self):
        # Mark's exact example for ESO 'Say' chat.
        self.assertEqual(
            plume.format_chat_reply_for_copy(
                "C'est sympa de te revoir ici.",
                sender="PlayerOne",
                channel="say",
                address_sender=True,  # Say never gets @Sender
                lowercase=True,
                emoticon="xD",
            ),
            "c'est sympa de te revoir ici. xD",
        )
        # Zone channel with @Sender + lowercase + :p preserves @Sender and :p.
        self.assertEqual(
            plume.format_chat_reply_for_copy(
                "Évidemment, j'arrive tout de suite !",
                sender="PlayerOne",
                channel="zone",
                address_sender=True,
                lowercase=True,
                emoticon=":p",
            ),
            "@PlayerOne évidemment, j'arrive tout de suite ! :p",
        )
        # Multi-word sender in guild chat preserves full sender casing.
        self.assertEqual(
            plume.format_chat_reply_for_copy(
                "À tout de suite !",
                sender="Aaa Bbb",
                channel="guild",
                address_sender=True,
                lowercase=True,
                emoticon=":)",
            ),
            "@Aaa Bbb à tout de suite ! :)",
        )
        # Existing @Sender prefix in reply stays intact without doubling.
        self.assertEqual(
            plume.format_chat_reply_for_copy(
                "@PlayerOne Merci beaucoup !",
                sender="PlayerOne",
                channel="zone",
                address_sender=True,
                lowercase=True,
                emoticon="xD",
            ),
            "@PlayerOne merci beaucoup ! xD",
        )

    def test_eso_350_char_cap_never_truncates_mid_emoticon_or_mid_word(self):
        long_reply = " ".join(["bonjour"] * 60)  # 479 chars
        out_say = plume.format_chat_reply_for_copy(
            long_reply, channel="say", lowercase=True, emoticon="xD", max_chars=350
        )
        self.assertLessEqual(len(out_say), 350)
        self.assertTrue(out_say.endswith(" bonjour xD"))

        out_zone = plume.format_chat_reply_for_copy(
            long_reply,
            sender="PlayerOne",
            channel="zone",
            address_sender=True,
            lowercase=True,
            emoticon=":'(",
            max_chars=350,
        )
        self.assertLessEqual(len(out_zone), 350)
        self.assertTrue(out_zone.startswith("@PlayerOne "))
        self.assertTrue(out_zone.endswith(" bonjour :'("))

    def test_prompts_are_completely_unaffected_by_copy_time_touches(self):
        base = dict(plume.DEFAULT_CONFIG)
        touched = dict(
            base,
            capture_reply_lowercase=True,
            capture_reply_emoticon="xD",
        )
        self.assertEqual(
            plume.build_reply_prompt(base),
            plume.build_reply_prompt(touched),
        )
        self.assertEqual(
            plume.build_quick_reply_prompt(base, "Friendly", channel="say"),
            plume.build_quick_reply_prompt(touched, "Friendly", channel="say"),
        )
        self.assertEqual(
            plume.build_quick_compose_prompt(base, "Friendly", channel="say"),
            plume.build_quick_compose_prompt(touched, "Friendly", channel="say"),
        )
        # Main-window translation prompt never mentions lowercase or auto-emoticon.
        main_prompt = plume.build_translation_prompt(
            plume.DIR_AUTO, plume.FORM_INFORMAL, plume.VARIANT_NEUTRAL
        )
        self.assertNotIn("capture_reply_lowercase", main_prompt)
        self.assertNotIn("capture_reply_emoticon", main_prompt)


# --- 5. Config coercion & portable profile round-trip -----------------------

class TestConfigAndPortableProfileV201(unittest.TestCase):
    def test_defaults_and_example_config_include_v201_keys(self):
        self.assertIs(plume.DEFAULT_CONFIG["capture_reply_lowercase"], False)
        self.assertEqual(plume.DEFAULT_CONFIG["capture_reply_emoticon"], "")
        example = json.loads(
            (ROOT / "plume_config.example.json").read_text(encoding="utf-8")
        )
        self.assertIs(example["capture_reply_lowercase"], False)
        self.assertEqual(example["capture_reply_emoticon"], "")

    def test_load_config_coerces_valid_and_invalid_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(plume, "config_dir", return_value=tmp):
                cfg = dict(
                    plume.DEFAULT_CONFIG,
                    capture_reply_lowercase=True,
                    capture_reply_emoticon="xD",
                )
                plume.save_config(cfg)
                loaded, err = plume.load_config()
                self.assertIsNone(err)
                self.assertIs(loaded["capture_reply_lowercase"], True)
                self.assertEqual(loaded["capture_reply_emoticon"], "xD")

                # Display label coerces cleanly to raw token.
                raw = dict(
                    plume.DEFAULT_CONFIG,
                    capture_reply_lowercase="yes",
                    capture_reply_emoticon=":p (playful)",
                )
                with open(plume.config_path(), "w", encoding="utf-8") as fh:
                    json.dump(raw, fh)
                loaded2, _ = plume.load_config()
                self.assertIs(loaded2["capture_reply_lowercase"], False)
                self.assertEqual(loaded2["capture_reply_emoticon"], ":p")

                # Unknown/emoji emoticon coerces safely to "".
                raw3 = dict(
                    plume.DEFAULT_CONFIG,
                    capture_reply_emoticon="😀",
                )
                with open(plume.config_path(), "w", encoding="utf-8") as fh:
                    json.dump(raw3, fh)
                loaded3, _ = plume.load_config()
                self.assertEqual(loaded3["capture_reply_emoticon"], "")

    def test_portable_profile_roundtrip_and_secret_disjointness(self):
        allowed = (
            set(plume._PORTABLE_COLLECTION_KEYS)
            | set(plume._PORTABLE_PREFERENCE_KEYS)
        )
        self.assertEqual(allowed & plume._PORTABLE_SECRET_KEYS, set())
        self.assertIn("capture_reply_lowercase", plume._PORTABLE_PREFERENCE_KEYS)
        self.assertIn("capture_reply_emoticon", plume._PORTABLE_PREFERENCE_KEYS)

        src = dict(
            plume.DEFAULT_CONFIG,
            anthropic_api_key="sk-secret-do-not-export",
            capture_reply_lowercase=True,
            capture_reply_emoticon="xD",
        )
        exported = plume.export_portable_profile(src)
        self.assertIs(exported["settings"]["capture_reply_lowercase"], True)
        self.assertEqual(exported["settings"]["capture_reply_emoticon"], "xD")
        self.assertNotIn("anthropic_api_key", exported["settings"])

        parsed = plume.parse_portable_profile(json.dumps(exported))
        local = dict(plume.DEFAULT_CONFIG, anthropic_api_key="sk-local")
        merged, _summary = plume.merge_portable_profile(local, parsed, mode="merge")
        self.assertIs(merged["capture_reply_lowercase"], True)
        self.assertEqual(merged["capture_reply_emoticon"], "xD")
        self.assertEqual(merged["anthropic_api_key"], "sk-local")


# --- 6. Streamlined Say flow, clipboard retry & GUI wiring ------------------

class TestSayInstantReplyFlowV201(unittest.TestCase):
    def test_banner_incoming_caption_frames_say_and_named_channels(self):
        self.assertEqual(
            plume.format_banner_incoming_caption("say", "PlayerOne"),
            "Say chat \u2014 PlayerOne said:",
        )
        self.assertEqual(
            plume.format_banner_incoming_caption("say", ""),
            "Say chat \u2014 They said:",
        )
        self.assertEqual(
            plume.format_banner_incoming_caption("zone", "PlayerOne"),
            "Zone \u2014 PlayerOne said:",
        )
        self.assertEqual(
            plume.format_banner_incoming_caption("", ""),
            "They said:",
        )
        # Garbled sender falls back cleanly without injecting junk.
        self.assertEqual(
            plume.format_banner_incoming_caption("say", "Bad|OCR\nName"),
            "Say chat \u2014 They said:",
        )

    def test_copy_text_with_retry_recovers_from_transient_contention(self):
        tcl_err = getattr(plume.tk, "TclError", RuntimeError)
        calls = {"n": 0, "appended": []}

        class FlakyWidget:
            def clipboard_clear(self):
                calls["n"] += 1
                if calls["n"] < 3:
                    raise tcl_err("clipboard busy")

            def clipboard_append(self, text):
                calls["appended"].append(text)

        sleeps = []
        ok = plume.copy_text_with_retry(
            FlakyWidget(), "salut ! xD", attempts=3, delay=0.01, sleep=sleeps.append
        )
        self.assertTrue(ok)
        self.assertEqual(calls["appended"], ["salut ! xD"])
        self.assertEqual(sleeps, [0.01, 0.01])

        # Fails cleanly when every attempt raises.
        class AlwaysBusy:
            def clipboard_clear(self):
                raise tcl_err("busy")

            def clipboard_append(self, _text):
                pass

        self.assertFalse(
            plume.copy_text_with_retry(
                AlwaysBusy(), "salut", attempts=2, delay=0.01, sleep=lambda _d: None
            )
        )
        self.assertFalse(plume.copy_text_with_retry(FlakyWidget(), ""))


@GUI
class TestSayReplyWiringAndWidgetsV201(unittest.TestCase):
    def _fake_app(self, **cfg_overrides):
        cfg = dict(
            plume.DEFAULT_CONFIG,
            anthropic_api_key="sk-test",
            privacy_ack=True,
            thread_memory=True,
            **cfg_overrides,
        )
        copied = []
        banner_calls = []
        phrasebook_calls = []
        thread = plume.ConversationThread()
        app = types.SimpleNamespace(
            config_data=cfg,
            _compose_bar=None,
            _compose_previous=0,
            _compose_id=0,
            _compose_cancel=threading.Event(),
            _compose_context=None,
            _thread=thread,
            _watch_last_copied_reply="",
            _copy=copied.append,
            _show_quick_reply_banner=lambda *a, **kw: banner_calls.append((a, kw)),
            _dismiss_quick_reply_banner=mock.Mock(),
            _show_window=mock.Mock(),
            _claude_privacy_ok=mock.Mock(),
            _capture_area=lambda: None,
            _current_tones=lambda: [],
            _current_writing_profile=lambda: {},
            _capture_post=lambda fn: fn(),
            _open_replies_from_quiet=mock.Mock(),
            _save_chat_to_phrasebook=lambda *a: phrasebook_calls.append(a) or "Saved",
            _new_conversation=mock.Mock(return_value=plume.THREAD_CLEARED_MESSAGE),
        )
        for name in (
            "_remember_turn",
            "_thread_context",
            "_show_quick_replies",
            "_quick_reply_pick",
            "_open_quick_compose",
            "_compose_close",
            "_compose_submit",
            "_compose_delivered",
        ):
            setattr(app, name, types.MethodType(getattr(plume.PlumeApp, name), app))
        return app, copied, banner_calls, phrasebook_calls, thread

    def test_say_quick_replies_apply_copy_touches_without_polluting_memory_or_phrasebook(self):
        app, copied, banner_calls, phrasebook_calls, thread = self._fake_app(
            capture_reply_lowercase=True,
            capture_reply_emoticon="xD",
        )
        data = {
            "incoming_english": "Nice to see you again!",
            "gloss": [],
            "choices": [
                {
                    "style": "Friendly",
                    "french": "C'est sympa de te revoir ici.",
                    "english": "Nice to see you here too.",
                    "trimmed": False,
                },
                {
                    "style": "Brief",
                    "french": "Merci, ravi de te revoir ! :)",
                    "english": "Thanks, glad to see you!",
                    "trimmed": False,
                },
            ],
        }
        app._show_quick_replies("[PlayerOne] says: Content de te revoir !", data)
        self.assertEqual(copied, ["c'est sympa de te revoir ici. xD"])
        self.assertEqual(
            app._watch_last_copied_reply, "c'est sympa de te revoir ici. xD"
        )
        kwargs = banner_calls[0][1]
        self.assertEqual(kwargs["incoming_caption"], "Say chat \u2014 PlayerOne said:")
        self.assertEqual(kwargs["reply_french"], "c'est sympa de te revoir ici. xD")
        self.assertEqual(
            [c["french"] for c in kwargs["choices"]],
            ["c'est sympa de te revoir ici. xD", "merci, ravi de te revoir ! :)"],
        )

        # Clicking choice 2 copies without double emoticon and returns note.
        note = kwargs["on_pick"](1)
        self.assertEqual(note, plume.BANNER_COPIED_CONFIRMATION)
        self.assertEqual(copied[-1], "merci, ravi de te revoir ! :)")

        # Thread memory and Phrasebook receive raw (un-touched) French.
        lines = thread.context(app.config_data)
        self.assertEqual(lines[-1]["text"], "Merci, ravi de te revoir ! :)")
        kwargs["on_phrasebook"](0)
        self.assertEqual(
            phrasebook_calls[0][2]["french"], "C'est sympa de te revoir ici."
        )

    def test_compose_delivered_honours_session_pills_and_keeps_raw_thread_memory(self):
        app, copied, banner_calls, _pb, thread = self._fake_app(
            capture_reply_lowercase=False,
            capture_reply_emoticon="",
        )
        app._compose_id = 4
        payload = (
            "ok",
            {
                "french": "C'est sympa de te revoir ici.",
                "english": "Nice to see you here again.",
            },
        )
        app._compose_delivered(
            4,
            payload,
            address_info=("PlayerOne", "say", False),
            copy_touches=(True, "xD"),
        )
        self.assertEqual(copied, ["c'est sympa de te revoir ici. xD"])
        self.assertEqual(
            banner_calls[0][1]["reply_french"], "c'est sympa de te revoir ici. xD"
        )
        # Re-clicking the single compose confirmation card copies again.
        note = banner_calls[0][1]["on_pick"](0)
        self.assertEqual(note, plume.BANNER_COPIED_CONFIRMATION)
        self.assertEqual(copied, ["c'est sympa de te revoir ici. xD"] * 2)
        # Thread memory keeps raw French.
        self.assertEqual(
            thread.context(app.config_data)[-1]["text"],
            "C'est sympa de te revoir ici.",
        )

    def test_quick_compose_bar_session_pills_toggle_and_cycle_cleanly(self):
        try:
            import tkinter as tk
            root = tk.Tk()
            root.withdraw()
        except Exception as exc:  # pragma: no cover - no display
            self.skipTest("no Tk display: {}".format(exc))
        self.addCleanup(root.destroy)

        with mock.patch.object(plume, "set_foreground_window"):
            bar = plume.QuickComposeBar(
                root,
                context_text="Replying (Say) to: Hello there!",
                initial_lowercase=False,
                initial_emoticon="xD",
            )
        self.addCleanup(bar.close)
        self.assertFalse(bar.reply_lowercase)
        self.assertEqual(bar.reply_emoticon, "xD")
        self.assertEqual(bar.lowercase_button.cget("text"), "Aa")
        self.assertEqual(bar.emoticon_button.cget("text"), "xD")

        bar.toggle_lowercase()
        self.assertTrue(bar.reply_lowercase)
        self.assertEqual(bar.lowercase_button.cget("text"), "lower")

        bar.cycle_emoticon()
        next_idx = (plume.CHAT_REPLY_EMOTICONS.index("xD") + 1) % len(
            plume.CHAT_REPLY_EMOTICONS
        )
        self.assertEqual(bar.reply_emoticon, plume.CHAT_REPLY_EMOTICONS[next_idx])

    def test_quick_reply_banner_renders_say_caption_and_re_copies_single_choice(self):
        try:
            import tkinter as tk
            root = tk.Tk()
            root.withdraw()
        except Exception as exc:  # pragma: no cover - no display
            self.skipTest("no Tk display: {}".format(exc))
        self.addCleanup(root.destroy)

        picked = []
        banner = plume.QuickReplyBanner(
            root,
            plume.QUICK_REPLY_BANNER_HEADER,
            incoming_english="Hello there!",
            incoming_caption="Say chat \u2014 PlayerOne said:",
            reply_french="salut ! xD",
            reply_english="Hi!",
            choices=[{"style": "Friendly", "french": "salut ! xD", "english": "Hi!"}],
            on_pick=lambda idx: (picked.append(idx), plume.BANNER_COPIED_CONFIRMATION)[1],
        )
        self.addCleanup(banner.dismiss)
        banner._pick(0)
        self.assertEqual(picked, [0])
        self.assertIsNotNone(banner._note_label)
        self.assertEqual(
            banner._note_label.cget("text"), plume.BANNER_COPIED_CONFIRMATION
        )


class TestVersionV201(unittest.TestCase):
    def test_app_version_is_2_01(self):
        self.assertEqual(plume.APP_VERSION, "2.10")


if __name__ == "__main__":
    unittest.main()
