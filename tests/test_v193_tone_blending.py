# Copyright (c) 2026 Mark Hawksworth. All rights reserved.
# Not to be copied or altered without express permission. See LICENSE.
"""v1.93: three-tone blending and tone lint.

Seven hard tone conflicts, two advisory soft tensions, a structured
resolution report (validate_tones is unchanged), a weighted tone prompt with
per-tone guardrails, and a local lint for added reassurance or laughter and
for a lost negation under Terse.

Headless: no network or Tk window.
"""
import itertools
import pathlib
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import plume  # noqa: E402

GUI = unittest.skipUnless(plume.GUI_AVAILABLE, "needs the app classes")
REAL = [t for t in plume.REGISTER_TONES if t != plume.TONE_NONE]


class TestConflictTable(unittest.TestCase):
    def test_table_is_sound(self):
        self.assertEqual(plume.verify_tone_conflict_table(), [])

    def test_seven_conflicts_two_tensions(self):
        self.assertEqual(len(plume.TONE_CONFLICTS), 7)
        self.assertEqual(len(plume.TONE_SOFT_TENSIONS), 2)

    def test_every_pair_is_two_distinct_catalogue_tones(self):
        for pair in plume.TONE_CONFLICTS:
            self.assertEqual(len(pair), 2)
            self.assertTrue(pair <= set(REAL))

    def test_conflicts_and_tensions_are_disjoint(self):
        self.assertFalse(set(plume.TONE_CONFLICTS) & set(plume.TONE_SOFT_TENSIONS))

    def test_the_three_new_conflicts(self):
        for a, b in (("Terse", "Reassuring"), ("Terse", "Courteous"),
                     ("Playful", "Direct")):
            with self.subTest(pair=(a, b)):
                self.assertIn(frozenset({a, b}), plume.TONE_CONFLICTS)
                self.assertEqual(plume.validate_tones([a, b]), [b])
                self.assertEqual(plume.validate_tones([b, a]), [a])

    def test_all_seven_resolve_to_the_later_tone_both_ways(self):
        for pair in plume.TONE_CONFLICTS:
            a, b = sorted(pair)
            self.assertEqual(plume.validate_tones([a, b]), [b])
            self.assertEqual(plume.validate_tones([b, a]), [a])

    def test_soft_tensions_keep_both(self):
        for pair in plume.TONE_SOFT_TENSIONS:
            a, b = sorted(pair)
            self.assertEqual(plume.validate_tones([a, b]), [a, b])

    def test_every_tone_has_one_boundary_line(self):
        self.assertEqual(set(plume.TONE_BOUNDARIES), set(REAL))
        for tone, line in plume.TONE_BOUNDARIES.items():
            self.assertTrue(line.startswith(tone + ":"))

    def test_verifier_catches_a_bad_table(self):
        with mock.patch.object(plume, "TONE_CONFLICTS",
                               plume.TONE_CONFLICTS + (frozenset({"Warm", "Bogus"}),)):
            self.assertTrue(plume.verify_tone_conflict_table())
        with mock.patch.object(
                plume, "TONE_SOFT_TENSIONS",
                dict(plume.TONE_SOFT_TENSIONS, **{})
                | {frozenset({"Terse", "Warm"}): "x"}):
            self.assertTrue(plume.verify_tone_conflict_table())

    def test_resolved_triples_never_hold_a_conflict(self):
        for combo in itertools.permutations(REAL, 3):
            tones = plume.validate_tones(list(combo))
            for a, b in itertools.combinations(tones, 2):
                self.assertNotIn(frozenset({a, b}), plume.TONE_CONFLICTS)


class TestValidateUnchanged(unittest.TestCase):
    def test_old_behaviours(self):
        self.assertEqual(plume.validate_tones(["Warm", "Warm"]), ["Warm"])
        self.assertEqual(plume.validate_tones("Warm"), [])
        self.assertEqual(plume.validate_tones(None), [])
        self.assertEqual(
            plume.validate_tones(["Warm", ["x"], {"a": 1}, "Precise"]),
            ["Warm", "Precise"])
        self.assertEqual(plume.validate_tones(["None", "Sarcastic", "Warm"]),
                         ["Warm"])

    def test_cap_at_three_ignores_the_rest(self):
        self.assertEqual(
            plume.validate_tones(["Warm", "Precise", "Direct", "Courteous"]),
            ["Warm", "Precise", "Direct"])

    def test_validate_equals_the_report_tones(self):
        samples = (["Terse", "Warm", "Direct"], ["Playful", "Direct", "Warm"],
                   [], ["Warm"] * 4, ["Direct", "Reassuring", "Terse", "Warm"])
        for sample in samples:
            self.assertEqual(plume.validate_tones(sample),
                             plume.resolve_tones_with_report(sample).tones)

    def test_legacy_saved_pair_normalises_on_load(self):
        cfg = plume.normalise_conversation_presets([
            {"name": "Chat", "tones": ["Terse", "Reassuring"]}]) \
            if hasattr(plume, "normalise_conversation_presets") else None
        if cfg:
            self.assertEqual(cfg[0]["tones"], ["Reassuring"])


class TestReport(unittest.TestCase):
    def test_clean_selection(self):
        r = plume.resolve_tones_with_report(["Warm", "Courteous"])
        self.assertEqual(r.tones, ["Warm", "Courteous"])
        self.assertEqual((r.conflicts, r.duplicates, r.tensions, r.truncated),
                         ([], [], [], []))

    def test_conflict_pair_is_dropped_then_kept(self):
        r = plume.resolve_tones_with_report(["Terse", "Reassuring"])
        self.assertEqual(r.conflicts, [("Terse", "Reassuring")])

    def test_duplicates(self):
        r = plume.resolve_tones_with_report(["Warm", "Warm", "Precise"])
        self.assertEqual(r.duplicates, ["Warm"])

    def test_truncated(self):
        r = plume.resolve_tones_with_report(
            ["Warm", "Precise", "Direct", "Courteous", "Terse"])
        self.assertEqual(r.truncated, ["Courteous", "Terse"])

    def test_unknown_and_none_are_not_reported(self):
        r = plume.resolve_tones_with_report(["None", "Bogus", 4, None, "Warm"])
        self.assertEqual(r, plume.ToneResolution(["Warm"], [], [], [], []))

    def test_tensions_in_slot_order(self):
        r = plume.resolve_tones_with_report(["Precise", "Warm"])
        self.assertEqual(r.tensions, [("Precise", "Warm")])
        r = plume.resolve_tones_with_report(["Courteous", "Warm", "Direct"])
        self.assertEqual(r.tensions, [("Courteous", "Direct")])

    def test_a_chain_names_the_surviving_tone(self):
        r = plume.resolve_tones_with_report(["Reassuring", "Terse", "Warm"])
        self.assertEqual(r.tones, ["Warm"])
        for dropped, kept in r.conflicts:
            self.assertIn(kept, r.tones)

    def test_junk_input(self):
        for junk in (None, 5, "Warm", {"a": 1}, b"x"):
            self.assertEqual(plume.resolve_tones_with_report(junk).tones, [])

    def test_advisory_text(self):
        r = plume.resolve_tones_with_report(["Reassuring", "Terse"])
        self.assertEqual(plume.tone_resolution_advisory(r),
                         "Terse replaced Reassuring (conflicting tones).")
        r = plume.resolve_tones_with_report(["Direct", "Courteous"])
        self.assertEqual(plume.tone_resolution_advisory(r),
                         "Direct + Courteous: kept both (Direct leads).")
        self.assertEqual(plume.tone_resolution_advisory(
            plume.resolve_tones_with_report(["Warm"])), "")

    def test_compatible_tones(self):
        self.assertEqual(plume.compatible_tones_for([]), REAL)
        self.assertNotIn("Reassuring", plume.compatible_tones_for(["Terse"]))
        self.assertNotIn("Terse", plume.compatible_tones_for(["Terse"]))
        self.assertIn("Direct", plume.compatible_tones_for(["Courteous"]))
        self.assertEqual(plume.compatible_tones_for("junk"), REAL)


class TestPrompt(unittest.TestCase):
    def test_empty_gives_nothing(self):
        self.assertEqual(plume.build_tone_instruction([]), "")
        self.assertEqual(plume.build_tone_instruction(None), "")

    def test_one_tone(self):
        text = plume.build_tone_instruction(["Warm"])
        self.assertIn("Primary tone: warm.", text)
        self.assertNotIn("secondary", text)
        self.assertNotIn("earlier tone leads", text)

    def test_two_tones(self):
        text = plume.build_tone_instruction(["Courteous", "Precise"])
        self.assertIn("Primary tone: courteous; secondary nuance: precise.", text)
        self.assertIn("earlier tone leads", text)
        self.assertNotIn("subtle accent", text)

    def test_three_tones(self):
        text = plume.build_tone_instruction(["Warm", "Courteous", "Precise"])
        self.assertIn("Primary tone: warm; secondary nuance: courteous; "
                      "subtle accent: precise.", text)

    def test_boundaries_only_for_active_tones(self):
        text = plume.build_tone_instruction(["Warm", "Precise"])
        self.assertIn(plume.TONE_BOUNDARIES["Warm"], text)
        self.assertIn(plume.TONE_BOUNDARIES["Precise"], text)
        self.assertNotIn(plume.TONE_BOUNDARIES["Playful"], text)

    def test_tension_clarifications(self):
        text = plume.build_tone_instruction(["Direct", "Courteous"])
        self.assertIn("Direct + Courteous: plain-spoken yet polite", text)
        text = plume.build_tone_instruction(["Precise", "Warm"])
        self.assertIn("Precise + Warm: exact wording without coldness", text)
        self.assertNotIn("without coldness",
                         plume.build_tone_instruction(["Warm", "Courteous"]))

    def test_blend_across_alternatives_only_with_several_tones(self):
        self.assertIn("every alternative",
                      plume.build_tone_instruction(["Warm", "Precise"]))
        self.assertNotIn("every alternative",
                         plume.build_tone_instruction(["Warm"]))

    def test_old_guarantees_kept(self):
        for tones in (["Warm"], ["Warm", "Precise", "Direct"]):
            text = plume.build_tone_instruction(tones)
            self.assertIn("background only", text)
            self.assertIn("source text wins", text.lower())
            self.assertIn("Preserve negation", text)
            self.assertIn("all five alternatives", text)

    def test_conflicting_input_is_resolved_first(self):
        text = plume.build_tone_instruction(["Terse", "Reassuring"])
        self.assertIn("Primary tone: reassuring", text)
        self.assertNotIn("terse", text.lower().split("use them solely")[0])

    def test_overhead_is_small(self):
        full = plume.build_tone_instruction(["Warm", "Precise", "Direct"])
        old = plume.build_tone_instruction(["Warm"])
        self.assertLess(len(full) - len(old), 900)

    def test_envelope_line_is_unchanged(self):
        env = plume.build_user_envelope("hello", tones=["Warm", "Precise"])
        self.assertIn("Tones: Warm, Precise", env)

    def test_reply_and_compose_prompts_carry_the_weighting(self):
        cfg = dict(plume.DEFAULT_CONFIG, tones=["Warm", "Courteous"])
        self.assertIn("secondary nuance: courteous",
                      plume.build_quick_reply_prompt(cfg, "Friendly"))
        self.assertIn("secondary nuance: courteous",
                      plume.build_quick_compose_prompt(cfg, "Friendly"))


class TestToneLint(unittest.TestCase):
    def lint(self, source, main, tones, variations=()):
        result = {"main_translation": main,
                  "variations": [{"translation": v} for v in variations]}
        return plume.tone_fidelity_notes(source, result, tones)

    def test_no_tones_no_notes(self):
        self.assertEqual(self.lint("Send it", "Ne t'inquiète pas", []), [])

    def test_added_reassurance_french(self):
        for phrase in ("Ne t'inquiète pas.", "Ne t’en fais pas.",
                       "Pas de souci.", "Ne vous inquiétez pas."):
            with self.subTest(phrase=phrase):
                self.assertEqual(
                    self.lint("I will send it", phrase + " Je l'envoie.",
                              ["Reassuring"]),
                    [plume.FIDELITY_TONE_EMBELLISH_NOTE])

    def test_added_reassurance_english(self):
        self.assertEqual(
            self.lint("Je l'envoie", "Don't worry, I'll send it.", ["Warm"]),
            [plume.FIDELITY_TONE_EMBELLISH_NOTE])

    def test_added_laughter(self):
        for word in ("haha", "hahaha", "mdr", "lol", "ptdr", "xD"):
            with self.subTest(word=word):
                self.assertEqual(
                    self.lint("I will send it", "Je l'envoie " + word,
                              ["Playful"]),
                    [plume.FIDELITY_TONE_EMBELLISH_NOTE])

    def test_marker_in_the_source_is_not_added(self):
        self.assertEqual(
            self.lint("Don't worry, I will send it", "Ne t'inquiète pas",
                      ["Reassuring"]), [])
        self.assertEqual(self.lint("mdr trop drôle", "lol so funny", ["Playful"]),
                         [])

    def test_alternatives_are_searched_too(self):
        self.assertEqual(
            self.lint("I will send it", "Je l'envoie.", ["Warm"],
                      variations=["Ne t'en fais pas, je l'envoie."]),
            [plume.FIDELITY_TONE_EMBELLISH_NOTE])

    def test_multiple_added_exclamations(self):
        self.assertEqual(
            self.lint("I will send it", "Je l'envoie ! Super !", ["Playful"]),
            [plume.FIDELITY_TONE_EMBELLISH_NOTE])
        self.assertEqual(
            self.lint("I will send it", "Je l'envoie !", ["Playful"]), [])
        self.assertEqual(
            self.lint("Great! Send it!", "Super ! Envoie-le !", ["Playful"]), [])

    def test_embellish_check_needs_a_warm_playful_or_reassuring_tone(self):
        self.assertEqual(
            self.lint("I will send it", "Ne t'inquiète pas", ["Precise"]), [])

    def test_negation_lost_under_terse(self):
        self.assertEqual(
            self.lint("I will not send it", "Je l'envoie.", ["Terse"]),
            [plume.FIDELITY_TONE_NEGATION_NOTE])
        self.assertEqual(
            self.lint("Je ne l'envoie pas", "I send it.", ["Terse"]),
            [plume.FIDELITY_TONE_NEGATION_NOTE])
        self.assertEqual(
            self.lint("I can't come", "Je viens.", ["Terse"]),
            [plume.FIDELITY_TONE_NEGATION_NOTE])

    def test_negation_kept_is_fine(self):
        self.assertEqual(
            self.lint("I will not send it", "Je ne l'envoie pas.", ["Terse"]), [])
        self.assertEqual(
            self.lint("Je n'ai rien", "I have nothing.", ["Terse"]), [])
        self.assertEqual(
            self.lint("I can't come", "Je n'y vais pas", ["Terse"]), [])

    def test_negation_check_needs_terse_and_a_negation(self):
        self.assertEqual(
            self.lint("I will not send it", "Je l'envoie.", ["Warm"]), [])
        self.assertEqual(
            self.lint("I will send it", "Je l'envoie.", ["Terse"]), [])

    def test_both_notes_together(self):
        notes = self.lint("I will not send it", "Ne t'inquiète pas.",
                          ["Terse", "Warm"])
        # Terse + Warm conflict: only Warm stays, so no negation check
        self.assertEqual(notes, [plume.FIDELITY_TONE_EMBELLISH_NOTE])
        notes = self.lint("I will not send it", "D'accord.",
                          ["Warm", "Terse"])
        self.assertEqual(notes, [plume.FIDELITY_TONE_NEGATION_NOTE])

    def test_notes_are_fixed_trusted_and_never_echo_text(self):
        notes = self.lint("Secret Quillon will not come", "Ne t'inquiète pas",
                          ["Reassuring"])
        for note in notes:
            self.assertIn(note, plume.TRUSTED_LOCAL_ADVISORIES)
            self.assertNotIn("Quillon", note)
            self.assertNotIn("inqui", note)

    def test_junk_never_raises(self):
        for source, result in ((None, None), (5, {}), ("x", {"main_translation": None}),
                               ("x", "text"), ("", {"variations": [None, 3]})):
            self.assertEqual(plume.tone_fidelity_notes(source, result, ["Terse"])
                             if isinstance(result, dict) else
                             plume.tone_fidelity_notes(source, result, ["Terse"]),
                             [])

    def test_fidelity_notes_includes_tone_notes(self):
        result = {"main_translation": "Ne t'inquiète pas, je l'envoie."}
        notes = plume.fidelity_notes("I will send it", result,
                                     tones=["Reassuring"])
        self.assertEqual(notes, [plume.FIDELITY_TONE_EMBELLISH_NOTE])
        self.assertEqual(plume.fidelity_notes("I will send it", result), [])

    def test_fidelity_notes_respects_the_cap_and_no_duplicates(self):
        result = {"main_translation": "Ne t'inquiète pas"}
        notes = plume.fidelity_notes("will send 12 items", result,
                                     tones=["Reassuring"])
        self.assertLessEqual(len(notes), plume.MAX_NOTES)
        self.assertEqual(len(notes), len(set(notes)))
        self.assertIn(plume.FIDELITY_NUMBER_NOTE, notes)

    def test_advisory_text_shows_tone_notes(self):
        text = plume.advisory_text_from_result(
            {"main_translation": "x"},
            local_notes=[plume.FIDELITY_TONE_EMBELLISH_NOTE])
        self.assertIn("reassurance", text)

    def test_lint_is_fast(self):
        import time
        result = {"main_translation": "Je l'envoie. " * 50}
        start = time.perf_counter()
        for _ in range(200):
            plume.tone_fidelity_notes("I will not send " * 20, result,
                                      ["Terse", "Warm"])
        self.assertLess((time.perf_counter() - start) / 200, 0.005)


@GUI
class TestToneChangeAdvisory(unittest.TestCase):
    def _app(self, values):
        class Var:
            def __init__(self, value):
                self.value = value

            def get(self):
                return self.value

            def set(self, value):
                self.value = value

        app = types.SimpleNamespace(
            tone_vars=[Var(v) for v in values], advisory=mock.Mock())
        app._on_tone_change = types.MethodType(
            plume.PlumeApp._on_tone_change, app)
        return app

    def test_conflict_message_names_both_tones(self):
        app = self._app(["Reassuring", "Terse", "None"])
        app._on_tone_change(slot=1)
        self.assertEqual([v.get() for v in app.tone_vars],
                         ["Terse", "None", "None"])
        text = app.advisory.configure.call_args[1]["text"]
        self.assertEqual(text, "Terse replaced Reassuring (conflicting tones).")

    def test_slot_just_changed_wins(self):
        app = self._app(["Terse", "Courteous", "None"])
        app._on_tone_change(slot=0)
        self.assertEqual([v.get() for v in app.tone_vars][0], "Terse")
        self.assertIn("Terse replaced Courteous",
                      app.advisory.configure.call_args[1]["text"])

    def test_tension_is_advisory_only(self):
        app = self._app(["Direct", "Courteous", "None"])
        app._on_tone_change(slot=1)
        self.assertEqual([v.get() for v in app.tone_vars],
                         ["Direct", "Courteous", "None"])
        self.assertIn("kept both", app.advisory.configure.call_args[1]["text"])

    def test_clean_choice_shows_nothing(self):
        app = self._app(["Warm", "Courteous", "None"])
        app._on_tone_change(slot=1)
        app.advisory.configure.assert_not_called()


class TestVersion(unittest.TestCase):
    def test_app_version(self):
        self.assertEqual(plume.APP_VERSION, "1.93")


if __name__ == "__main__":
    unittest.main()
