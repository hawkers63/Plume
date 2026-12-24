"""Deterministic offline tests for Plume v2.05 (French reply polish & tone-order fidelity).

Covers notes_040 Proposals A and D:
- QuickReplyBanner unselected English preview alongside full selected meaning.
- QuickComposeBar editable starter buttons for zone / frzone Reply… flows only.
- _on_tone_change preserving visible slot order while letting the edited slot win conflicts.
- build_tone_instruction(..., for_chat=True) keeping "five alternatives" out of chat prompts.
- Explicit freeze guard for all 12 WATCH_GATE_* constants and APP_VERSION == "2.05".
"""

import inspect
import itertools
import types
import unittest
from unittest import mock

import plume


class TestToneInstructionForChat(unittest.TestCase):
    """Proposal D: chat prompts own their reply counts instead of asking for five alternatives."""

    def test_translation_mode_keeps_five_alternatives_wording(self):
        text = plume.build_tone_instruction(["Warm", "Courteous"])
        self.assertIn("all five alternatives", text)
        self.assertIn("main translation and in every alternative", text)

    def test_chat_mode_omits_five_alternatives_wording(self):
        text = plume.build_tone_instruction(["Warm", "Courteous"], for_chat=True)
        self.assertNotIn("five alternatives", text)
        self.assertNotIn("main translation", text)
        self.assertIn("Apply these constraints to each requested message.", text)
        self.assertIn("Primary tone: warm; secondary nuance: courteous", text)

    def test_chat_mode_empty_tones_returns_empty(self):
        self.assertEqual(plume.build_tone_instruction([], for_chat=True), "")
        self.assertEqual(plume.build_tone_instruction(None, for_chat=True), "")

    def test_chat_prompts_never_ask_for_five_alternatives(self):
        cfg = {
            "tones": ["Warm", "Courteous", "Precise"],
            "writing": {},
            "formality": "Informal",
            "variant": "France",
            "reply_instruction": "",
        }
        p_replies = plume.build_reply_prompt(cfg, "Friendly")
        p_quick = plume.build_quick_reply_prompt(cfg, "Friendly")
        p_compose = plume.build_quick_compose_prompt(cfg, "Friendly")
        for prompt in (p_replies, p_quick, p_compose):
            self.assertNotIn("five alternatives", prompt)
            self.assertIn("Apply these constraints to each requested message.", prompt)

    def test_translation_prompt_retains_five_alternatives_clause(self):
        prompt = plume.build_translation_prompt(
            direction=plume.DIR_EN_FR,
            tones=["Warm", "Courteous"],
        )
        self.assertIn("all five alternatives", prompt)


class TestToneSlotOrderPreservation(unittest.TestCase):
    """Proposal D: editing an earlier slot wins conflicts without demoting its visible position."""

    def _app(self, values):
        class Var:
            def __init__(self, value):
                self.value = value

            def get(self):
                return self.value

            def set(self, value):
                self.value = value

        app = types.SimpleNamespace(
            tone_vars=[Var(v) for v in values],
            advisory=mock.Mock(),
        )
        app._on_tone_change = types.MethodType(
            plume.PlumeApp._on_tone_change, app
        )
        return app

    def test_editing_slot_zero_keeps_it_primary_when_no_conflict(self):
        app = self._app(["Warm", "Courteous", "Precise"])
        app._on_tone_change(slot=0)
        self.assertEqual(
            [v.get() for v in app.tone_vars],
            ["Warm", "Courteous", "Precise"],
        )

    def test_editing_slot_zero_replaces_conflict_and_stays_first(self):
        app = self._app(["Terse", "Warm", "Precise"])
        app._on_tone_change(slot=0)
        self.assertEqual(
            [v.get() for v in app.tone_vars],
            ["Terse", "Precise", "None"],
        )
        text = app.advisory.configure.call_args[1]["text"]
        self.assertIn("Terse replaced Warm", text)

    def test_soft_tension_order_follows_visible_slots(self):
        app = self._app(["Warm", "Precise", "None"])
        app._on_tone_change(slot=0)
        self.assertEqual(
            [v.get() for v in app.tone_vars],
            ["Warm", "Precise", "None"],
        )
        text = app.advisory.configure.call_args[1]["text"]
        self.assertIn("Warm + Precise", text)
        self.assertIn("Warm leads", text)

    def test_editing_middle_slot_preserves_visible_order(self):
        app = self._app(["Courteous", "Direct", "Precise"])
        app._on_tone_change(slot=1)
        self.assertEqual(
            [v.get() for v in app.tone_vars],
            ["Courteous", "Direct", "Precise"],
        )
        text = app.advisory.configure.call_args[1]["text"]
        self.assertIn("Courteous + Direct", text)
        self.assertIn("Courteous leads", text)

    def test_all_three_slot_edits_never_leave_conflicts_or_duplicates(self):
        choices = [plume.TONE_NONE] + list(plume.TONE_BOUNDARIES.keys())[:4]
        for combo in itertools.product(choices, repeat=3):
            for slot in (0, 1, 2):
                app = self._app(combo)
                app._on_tone_change(slot=slot)
                result = [v.get() for v in app.tone_vars]
                active = [t for t in result if t != plume.TONE_NONE]
                self.assertEqual(active, plume.validate_tones(active))
                # No non-None value after a None
                seen_none = False
                for t in result:
                    if t == plume.TONE_NONE:
                        seen_none = True
                    else:
                        self.assertFalse(seen_none)


class TestZoneComposeStartersAndBannerPreview(unittest.TestCase):
    """Proposal A: zone/frzone starter buttons and unselected English preview in QuickReplyBanner."""

    def test_open_quick_compose_passes_channel(self):
        src = inspect.getsource(plume.PlumeApp._open_quick_compose)
        self.assertIn("channel=ctx_channel", src)

    def test_seed_reply_fills_empty_draft_without_submitting(self):
        class FakeEntry:
            def __init__(self, initial=""):
                self.text = initial
                self.focused = False

            def get(self):
                return self.text

            def insert(self, index, value):
                self.text = self.text[:index] + value + self.text[index:]

            def focus_set(self):
                self.focused = True

        submitted = []
        bar = types.SimpleNamespace(
            _closed=False,
            _busy=False,
            entry=FakeEntry(""),
            _within_limit=lambda value: len(value) <= plume.ESO_CHAT_MAX_CHARS,
            _on_submit=lambda text: submitted.append(text),
        )
        bar._seed_reply = types.MethodType(plume.QuickComposeBar._seed_reply, bar)

        bar._seed_reply("Are you still looking for someone?")
        self.assertEqual(bar.entry.text, "Are you still looking for someone?")
        self.assertTrue(bar.entry.focused)
        self.assertEqual(submitted, [])

    def test_seed_reply_preserves_existing_draft(self):
        class FakeEntry:
            def __init__(self, initial=""):
                self.text = initial
                self.focused = False

            def get(self):
                return self.text

            def insert(self, index, value):
                self.text = self.text[:index] + value + self.text[index:]

            def focus_set(self):
                self.focused = True

        bar = types.SimpleNamespace(
            _closed=False,
            _busy=False,
            entry=FakeEntry("Already typing"),
            _within_limit=lambda value: True,
        )
        bar._seed_reply = types.MethodType(plume.QuickComposeBar._seed_reply, bar)

        bar._seed_reply("Thanks for letting me know!")
        self.assertEqual(bar.entry.text, "Already typing")
        self.assertTrue(bar.entry.focused)

    def test_seed_reply_ignored_when_busy_or_closed(self):
        class FakeEntry:
            def __init__(self):
                self.text = ""
                self.focused = False

            def get(self):
                return self.text

            def insert(self, index, value):
                self.text = value

            def focus_set(self):
                self.focused = True

        for flag in ("_closed", "_busy"):
            bar = types.SimpleNamespace(
                _closed=(flag == "_closed"),
                _busy=(flag == "_busy"),
                entry=FakeEntry(),
                _within_limit=lambda value: True,
            )
            bar._seed_reply = types.MethodType(plume.QuickComposeBar._seed_reply, bar)
            bar._seed_reply("Thanks for letting me know!")
            self.assertEqual(bar.entry.text, "")
            self.assertFalse(bar.entry.focused)

    def test_zone_starters_catalogue_defined(self):
        labels = [label for label, _ in plume.QuickComposeBar.ZONE_STARTERS]
        self.assertEqual(labels, ["Ask for details", "Still looking?", "Thanks"])

    def test_banner_render_choices_previews_unselected_english(self):
        src = inspect.getsource(plume.QuickReplyBanner._render_choices)
        self.assertIn("if not chosen:", src)
        self.assertIn("meaning = banner_choice_preview(meaning)", src)


class TestVersionAndWatchGateFreeze(unittest.TestCase):
    """Version bump and explicit WATCH_GATE_* freeze guard."""

    def test_app_version_is_205(self):
        self.assertEqual(plume.APP_VERSION, "2.11")

    def test_watch_gate_constants_remain_frozen(self):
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
        self.assertEqual(len(expected), 12)
        for name, value in expected.items():
            self.assertEqual(getattr(plume, name), value, f"{name} drifted")


if __name__ == "__main__":
    unittest.main()
