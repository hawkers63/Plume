# Copyright (c) 2026 Mark Hawksworth. All rights reserved.
# Not to be copied or altered without express permission. See LICENSE.
"""v1.94: writing style presets.

Five built-in styles, up to 16 of the user's own (Mode, Strength, Role and
Tones only), save / update in place / rename / delete, opt-in starter text
and a Style dropdown on the remember row. Direction, Formality, Me/You gender
and Situation are never touched, and nothing translates on its own.

Headless: no network; widget tests use stand-ins.
"""
import json
import pathlib
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import plume  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
GUI = unittest.skipUnless(plume.GUI_AVAILABLE, "needs the app classes")


def upsert(presets, name="Raid", **kw):
    fields = dict(mode="Translate", strength="Balanced", role="Friend",
                  tones=["Warm"])
    fields.update(kw)
    return plume.upsert_user_writing_preset(presets, name, **fields)


class TestBuiltins(unittest.TestCase):
    def test_five_with_the_agreed_names(self):
        self.assertEqual(
            [p["name"] for p in plume.WRITING_PRESETS],
            ["Source-led neutral", "ESO friendly chat", "Warm friend",
             "Courteous colleague", "Proofread & translate"])

    def test_every_field_is_a_valid_choice(self):
        for preset in plume.WRITING_PRESETS:
            self.assertIn(preset["mode"], plume.WRITING_MODES)
            self.assertIn(preset["strength"], plume.WRITING_STRENGTHS)
            self.assertIn(preset["role"], plume.WRITING_ROLES)

    def test_tones_are_conflict_free_and_unchanged_by_validation(self):
        for preset in plume.WRITING_PRESETS:
            self.assertEqual(plume.validate_tones(preset["tones"]),
                             list(preset["tones"]))
            self.assertEqual(
                plume.resolve_tones_with_report(preset["tones"]).conflicts, [])

    def test_neutral_adds_nothing_to_the_prompt(self):
        neutral, _ = plume.find_writing_preset("Source-led neutral", [])
        self.assertEqual(plume.build_tone_instruction(neutral["tones"]), "")
        self.assertEqual(plume.build_writing_profile_instruction(neutral), "")

    def test_proofread_uses_correct_then_translate(self):
        preset, builtin = plume.find_writing_preset("Proofread & translate", [])
        self.assertTrue(builtin)
        self.assertEqual(preset["mode"], plume.WRITING_MODE_CORRECT_THEN_TRANSLATE)

    def test_find_returns_a_copy_with_empty_starter(self):
        preset, builtin = plume.find_writing_preset("Warm friend", [])
        self.assertEqual((preset["tones"], preset["starter_text"], builtin),
                         (["Warm", "Reassuring"], "", True))
        preset["tones"].append("x")
        again, _ = plume.find_writing_preset("Warm friend", [])
        self.assertEqual(again["tones"], ["Warm", "Reassuring"])

    def test_presets_carry_no_direction_gender_or_situation(self):
        for preset in plume.WRITING_PRESETS:
            for key in ("direction", "french_formality", "speaker_gender",
                        "recipient_gender", "situation"):
                self.assertNotIn(key, preset)


class TestNormalise(unittest.TestCase):
    def test_clean_entry(self):
        got = plume.normalise_writing_preset({
            "name": "  Raid  call ", "mode": "Translate", "strength": "Light",
            "role": "Friend", "tones": ["Warm", "Direct"], "id": "abc",
            "starter_text": " Hi all "})
        self.assertEqual(got, {
            "version": 1, "id": "abc", "name": "Raid call", "mode": "Translate",
            "strength": "Light", "role": "Friend", "tones": ["Warm", "Direct"],
            "starter_text": "Hi all"})

    def test_junk_entries_are_dropped(self):
        for junk in (None, 5, "x", [], {}, {"name": ""}, {"name": "  "},
                     {"name": 7}):
            self.assertIsNone(plume.normalise_writing_preset(junk))

    def test_bad_choices_fall_back(self):
        got = plume.normalise_writing_preset({
            "name": "X", "mode": "Nope", "strength": 3, "role": None,
            "tones": "Warm"})
        self.assertEqual((got["mode"], got["strength"], got["role"], got["tones"]),
                         ("Translate", "Source-led", "General", []))

    def test_tones_are_resolved(self):
        got = plume.normalise_writing_preset(
            {"name": "X", "tones": ["Terse", "Reassuring", "Warm", "Direct"]})
        self.assertEqual(got["tones"], plume.validate_tones(
            ["Terse", "Reassuring", "Warm", "Direct"]))

    def test_missing_id_is_generated_and_unique(self):
        a = plume.normalise_writing_preset({"name": "A"})
        b = plume.normalise_writing_preset({"name": "B"})
        self.assertTrue(a["id"])
        self.assertNotEqual(a["id"], b["id"])

    def test_starter_text_is_capped_and_clean(self):
        long = "word " * 200
        got = plume.normalise_writing_preset({"name": "X", "starter_text": long})
        self.assertLessEqual(len(got["starter_text"]),
                             plume.WRITING_PRESET_STARTER_MAX_CHARS)
        got = plume.normalise_writing_preset(
            {"name": "X", "starter_text": "a\x00b\x07c\r\nd"})
        self.assertEqual(got["starter_text"], "abc\nd")
        self.assertEqual(plume.normalise_writing_preset(
            {"name": "X", "starter_text": 5})["starter_text"], "")

    def test_name_is_capped(self):
        got = plume.normalise_writing_preset({"name": "n" * 200})
        self.assertLessEqual(len(got["name"]), plume.PRESET_NAME_MAX)


class TestUserList(unittest.TestCase):
    def test_not_a_list(self):
        for junk in (None, {}, "x", 4):
            self.assertEqual(plume.normalise_user_writing_presets(junk), [])

    def test_capped_at_sixteen(self):
        many = [{"name": "S{}".format(i)} for i in range(40)]
        self.assertEqual(len(plume.normalise_user_writing_presets(many)),
                         plume.MAX_USER_WRITING_PRESETS)
        self.assertEqual(plume.MAX_USER_WRITING_PRESETS, 16)

    def test_duplicate_ids_dropped(self):
        got = plume.normalise_user_writing_presets(
            [{"name": "A", "id": "1"}, {"name": "B", "id": "1"}])
        self.assertEqual([p["name"] for p in got], ["A"])

    def test_duplicate_and_builtin_names_get_suffixes(self):
        got = plume.normalise_user_writing_presets([
            {"name": "Raid"}, {"name": "raid"}, {"name": "Warm friend"},
            {"name": plume.WRITING_PRESET_PLACEHOLDER}])
        names = [p["name"] for p in got]
        self.assertEqual(names[:3], ["Raid", "raid (2)", "Warm friend (2)"])
        self.assertEqual(len({n.casefold() for n in names}), len(names))

    def test_idempotent(self):
        once = plume.normalise_user_writing_presets(
            [{"name": "A"}, {"name": "a"}])
        self.assertEqual(plume.normalise_user_writing_presets(once), once)

    def test_menu_values_order(self):
        values = plume.writing_preset_menu_values([{"name": "Mine"}])
        self.assertEqual(values[0], plume.WRITING_PRESET_PLACEHOLDER)
        self.assertEqual(values[1:6], [p["name"] for p in plume.WRITING_PRESETS])
        self.assertEqual(values[-1], "Mine")

    def test_menu_values_junk(self):
        self.assertEqual(len(plume.writing_preset_menu_values(None)), 6)

    def test_find_user_preset(self):
        listed = upsert([])
        preset, builtin = plume.find_writing_preset("Raid", listed)
        self.assertEqual((preset["name"], builtin), ("Raid", False))
        self.assertEqual(plume.find_writing_preset("Nope", listed), (None, False))
        self.assertEqual(plume.find_writing_preset(None, listed), (None, False))


class TestUpsert(unittest.TestCase):
    def test_adds_a_new_style(self):
        got = upsert([])
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["tones"], ["Warm"])
        self.assertEqual(got[0]["starter_text"], "")

    def test_same_name_updates_in_place_keeping_the_id(self):
        first = upsert([], tones=["Warm"], starter_text="Hello")
        second = upsert(first, name="raid", tones=["Direct"], role="Colleague")
        self.assertEqual(len(second), 1)
        self.assertEqual(second[0]["id"], first[0]["id"])
        self.assertEqual((second[0]["tones"], second[0]["role"]),
                         (["Direct"], "Colleague"))
        self.assertEqual(second[0]["name"], "raid")

    def test_update_keeps_starter_unless_given(self):
        first = upsert([], starter_text="Hello")
        self.assertEqual(upsert(first)[0]["starter_text"], "Hello")
        self.assertEqual(upsert(first, starter_text="")[0]["starter_text"], "")
        self.assertEqual(upsert(first, starter_text="New")[0]["starter_text"], "New")

    def test_rename_by_id(self):
        first = upsert([], name="Old")
        second = upsert(first, name="New", preset_id=first[0]["id"])
        self.assertEqual([(p["name"], p["id"]) for p in second],
                         [("New", first[0]["id"])])

    def test_rename_onto_another_name_is_refused(self):
        listed = upsert(upsert([], name="A"), name="B")
        with self.assertRaises(plume.WritingPresetError):
            upsert(listed, name="a", preset_id=listed[1]["id"])

    def test_builtin_names_are_refused_any_case(self):
        for name in ("Warm friend", "warm FRIEND", "Proofread & translate",
                     plume.WRITING_PRESET_PLACEHOLDER):
            with self.subTest(name=name), self.assertRaises(plume.WritingPresetError):
                upsert([], name=name)

    def test_empty_name_refused(self):
        for name in ("", "   ", None):
            with self.assertRaises(plume.WritingPresetError):
                upsert([], name=name)

    def test_full_list_refuses_a_new_style_but_allows_an_update(self):
        listed = []
        for i in range(plume.MAX_USER_WRITING_PRESETS):
            listed = upsert(listed, name="S{}".format(i))
        with self.assertRaises(plume.WritingPresetError) as ctx:
            upsert(listed, name="One more")
        self.assertIn("16", str(ctx.exception))
        self.assertEqual(len(upsert(listed, name="S3", role="Customer")), 16)

    def test_does_not_mutate_the_input(self):
        first = upsert([])
        snapshot = json.dumps(first)
        upsert(first, tones=["Direct"])
        self.assertEqual(json.dumps(first), snapshot)

    def test_bad_choices_are_normalised_on_save(self):
        got = upsert([], mode="x", strength="y", role="z", tones=["Terse", "Warm"])
        self.assertEqual((got[0]["mode"], got[0]["strength"], got[0]["role"]),
                         ("Translate", "Source-led", "General"))
        self.assertEqual(got[0]["tones"], ["Warm"])


class TestDelete(unittest.TestCase):
    def test_delete_by_name(self):
        listed = upsert(upsert([], name="A"), name="B")
        self.assertEqual([p["name"] for p in
                          plume.delete_user_writing_preset(listed, "A")], ["B"])

    def test_unknown_or_builtin_name_changes_nothing(self):
        listed = upsert([])
        for name in ("Nope", "Warm friend", None):
            self.assertEqual(plume.delete_user_writing_preset(listed, name), listed)


class TestConfig(unittest.TestCase):
    def test_default_is_empty(self):
        self.assertEqual(plume.DEFAULT_CONFIG["user_writing_presets"], [])

    def test_example_config_lists_the_key(self):
        data = json.loads((ROOT / "plume_config.example.json").read_text("utf-8"))
        self.assertEqual(data["user_writing_presets"], [])

    def _load(self, raw):
        import os
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, plume.CONFIG_FILENAME)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(raw, fh)
            with mock.patch.object(plume, "config_path", return_value=path):
                config, _error = plume.load_config()
        return config

    def test_missing_key_loads_empty(self):
        self.assertEqual(self._load({})["user_writing_presets"], [])

    def test_normalised_on_load(self):
        config = self._load({"user_writing_presets": [
            {"name": "Raid", "tones": ["Terse", "Reassuring"], "role": "Boss"},
            {"nonsense": True}, "junk",
            {"name": "Warm friend"}]})
        got = config["user_writing_presets"]
        self.assertEqual([p["name"] for p in got], ["Raid", "Warm friend (2)"])
        self.assertEqual(got[0]["tones"], ["Reassuring"])
        self.assertEqual(got[0]["role"], "General")

    def test_a_non_list_loads_empty(self):
        self.assertEqual(self._load({"user_writing_presets": "x"})[
            "user_writing_presets"], [])

    def test_settings_keep_the_live_list(self):
        src = (ROOT / "plume.py").read_text("utf-8")
        self.assertIn('self._config["user_writing_presets"] =', src)

    def test_saved_config_round_trips(self):
        listed = upsert([], starter_text="Hi")
        self.assertEqual(plume.normalise_user_writing_presets(
            json.loads(json.dumps(listed))), listed)


class _Var:
    def __init__(self, value=""):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class _Box:
    def __init__(self, text=""):
        self.text = text

    def delete(self, *_a):
        self.text = ""

    def insert(self, _i, text):
        self.text = text


@GUI
class TestApply(unittest.TestCase):
    def _app(self, presets=(), typed="", result_source=""):
        app = types.SimpleNamespace(
            config_data={"user_writing_presets": list(presets)},
            tone_vars=[_Var("None") for _ in range(plume.MAX_TONES)],
            _writing_vars={"mode": _Var("Translate"), "strength": _Var("Source-led"),
                           "role": _Var("General")},
            direction_var=_Var("Auto-detect"), formality_var=_Var("Informal (tu)"),
            speaker_gender_var=_Var("Feminine"), recipient_gender_var=_Var("Feminine"),
            situation_entry=mock.Mock(), input_box=_Box(typed),
            _result_source_text=result_source,
            _input_text=lambda: app.input_box.text,
            _on_input_change=mock.Mock(), _on_toolbar_change=mock.Mock(),
            advisory=mock.Mock(), style_var=_Var(), style_menu=mock.Mock(),
        )
        app._apply_writing_preset = types.MethodType(
            plume.PlumeApp._apply_writing_preset, app)
        return app

    def test_builtin_sets_mode_strength_role_and_tones(self):
        app = self._app()
        app._apply_writing_preset("Proofread & translate")
        self.assertEqual({k: v.get() for k, v in app._writing_vars.items()},
                         {"mode": plume.WRITING_MODE_CORRECT_THEN_TRANSLATE,
                          "strength": "Light", "role": "General"})
        self.assertEqual([v.get() for v in app.tone_vars], ["Precise", "None", "None"])

    def test_unrelated_controls_are_untouched(self):
        app = self._app()
        app._apply_writing_preset("Warm friend")
        self.assertEqual(app.direction_var.get(), "Auto-detect")
        self.assertEqual(app.formality_var.get(), "Informal (tu)")
        self.assertEqual(app.speaker_gender_var.get(), "Feminine")
        app.situation_entry.delete.assert_not_called()
        app.situation_entry.insert.assert_not_called()

    def test_clears_old_tones(self):
        app = self._app()
        for var, tone in zip(app.tone_vars, ("Direct", "Courteous", "Warm")):
            var.set(tone)
        app._apply_writing_preset("Source-led neutral")
        self.assertEqual([v.get() for v in app.tone_vars], ["None"] * 3)

    def test_unknown_name_and_placeholder_do_nothing(self):
        app = self._app()
        for name in ("Nope", plume.WRITING_PRESET_PLACEHOLDER):
            app._apply_writing_preset(name)
        self.assertEqual(app._writing_vars["role"].get(), "General")
        app._on_toolbar_change.assert_not_called()

    def test_never_translates(self):
        src = (ROOT / "plume.py").read_text("utf-8")
        body = src.split("def _apply_writing_preset", 1)[1].split("def _commit_writing", 1)[0]
        for call in ("_translate(", "_run_selected_mode(", "_correct_then_translate(",
                     "translate("):
            self.assertNotIn(call, body)

    def test_user_style_with_starter_fills_an_empty_input(self):
        listed = upsert([], tones=["Direct"], starter_text="Hi all")
        app = self._app(listed)
        app._apply_writing_preset("Raid")
        self.assertEqual(app.input_box.text, "Hi all")
        self.assertEqual([v.get() for v in app.tone_vars][0], "Direct")

    def test_starter_asks_before_replacing_a_draft(self):
        listed = upsert([], starter_text="Hi all")
        app = self._app(listed, typed="my draft")
        with mock.patch.object(plume.messagebox, "askyesno",
                               return_value=False) as ask:
            app._apply_writing_preset("Raid")
        ask.assert_called_once()
        self.assertEqual(app.input_box.text, "my draft")
        self.assertEqual(app._writing_vars["role"].get(), "Friend")  # still applied
        with mock.patch.object(plume.messagebox, "askyesno", return_value=True):
            app._apply_writing_preset("Raid")
        self.assertEqual(app.input_box.text, "Hi all")

    def test_a_translated_source_is_not_a_draft(self):
        listed = upsert([], starter_text="Hi all")
        app = self._app(listed, typed="old text", result_source="old text")
        with mock.patch.object(plume.messagebox, "askyesno") as ask:
            app._apply_writing_preset("Raid")
        ask.assert_not_called()
        self.assertEqual(app.input_box.text, "Hi all")

    def test_no_starter_leaves_the_input_alone(self):
        app = self._app(upsert([]), typed="my draft")
        with mock.patch.object(plume.messagebox, "askyesno") as ask:
            app._apply_writing_preset("Raid")
        ask.assert_not_called()
        self.assertEqual(app.input_box.text, "my draft")

    def test_builtins_have_no_starter(self):
        app = self._app(typed="my draft")
        with mock.patch.object(plume.messagebox, "askyesno") as ask:
            for preset in plume.WRITING_PRESETS:
                app._apply_writing_preset(preset["name"])
        ask.assert_not_called()
        self.assertEqual(app.input_box.text, "my draft")


@GUI
class TestSaveFlow(unittest.TestCase):
    def _app(self, presets=(), selected=None, typed=""):
        app = types.SimpleNamespace(
            config_data={"user_writing_presets": list(presets)},
            style_var=_Var(selected or plume.WRITING_PRESET_PLACEHOLDER),
            style_menu=mock.Mock(), advisory=mock.Mock(),
            input_box=_Box(typed), _input_text=lambda: app.input_box.text,
            _current_writing_profile=lambda: {
                "mode": "Translate", "strength": "Light", "role": "Colleague"},
            _current_tones=lambda: ["Courteous", "Direct"],
        )
        for name in ("_save_writing_preset_dialog", "_commit_writing_presets",
                     "_refresh_style_menu", "_delete_writing_preset",
                     "_style_notice"):
            setattr(app, name, types.MethodType(getattr(plume.PlumeApp, name), app))
        return app

    def _run(self, app, name, answers=(), save_ok=True):
        dialog = mock.Mock(get_input=mock.Mock(return_value=name))
        with mock.patch.object(plume.ctk, "CTkInputDialog", return_value=dialog), \
                mock.patch.object(plume.messagebox, "askyesno",
                                  side_effect=list(answers)) as ask, \
                mock.patch.object(plume.messagebox, "showinfo") as info, \
                mock.patch.object(plume.messagebox, "showerror") as err, \
                mock.patch.object(plume, "save_config",
                                  side_effect=None if save_ok else OSError()) as save:
            app._save_writing_preset_dialog()
        return ask, info, err, save

    def test_new_style_saved_and_selected(self):
        app = self._app()
        _ask, _info, _err, save = self._run(app, "Raid")
        saved = app.config_data["user_writing_presets"]
        self.assertEqual([(p["name"], p["tones"], p["role"]) for p in saved],
                         [("Raid", ["Courteous", "Direct"], "Colleague")])
        self.assertEqual(app.style_var.get(), "Raid")
        self.assertEqual(save.call_args[0][0]["user_writing_presets"], saved)

    def test_cancelled_name_saves_nothing(self):
        app = self._app()
        for name in (None, "", "  "):
            *_x, save = self._run(app, name)
            save.assert_not_called()

    def test_builtin_name_is_refused_with_a_message(self):
        app = self._app()
        _ask, info, _err, save = self._run(app, "Warm friend")
        info.assert_called_once()
        save.assert_not_called()
        self.assertEqual(app.config_data["user_writing_presets"], [])

    def test_existing_name_asks_then_updates_in_place(self):
        listed = upsert([], tones=["Warm"], starter_text="Keep me")
        app = self._app(listed)
        self._run(app, "raid", answers=[True])
        saved = app.config_data["user_writing_presets"]
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0]["id"], listed[0]["id"])
        self.assertEqual(saved[0]["tones"], ["Courteous", "Direct"])
        self.assertEqual(saved[0]["starter_text"], "Keep me")

    def test_declining_the_update_changes_nothing(self):
        app = self._app(upsert([]))
        *_x, save = self._run(app, "Raid", answers=[False])
        save.assert_not_called()

    def test_rename_when_a_user_style_is_selected(self):
        listed = upsert([], name="Old")
        app = self._app(listed, selected="Old")
        self._run(app, "New", answers=[True])
        saved = app.config_data["user_writing_presets"]
        self.assertEqual([(p["name"], p["id"]) for p in saved],
                         [("New", listed[0]["id"])])

    def test_new_name_with_no_rename_saves_a_copy(self):
        listed = upsert([], name="Old")
        app = self._app(listed, selected="Old")
        self._run(app, "Copy", answers=[False])
        self.assertEqual([p["name"] for p in app.config_data["user_writing_presets"]],
                         ["Old", "Copy"])

    def test_a_builtin_selection_never_offers_rename(self):
        app = self._app(selected="Warm friend")
        ask, *_ = self._run(app, "Mine")
        ask.assert_not_called()

    def test_starter_text_is_off_unless_confirmed(self):
        app = self._app(typed="private phrase")
        ask, *_ = self._run(app, "Raid", answers=[False])
        self.assertEqual(ask.call_count, 1)
        self.assertEqual(app.config_data["user_writing_presets"][0]["starter_text"], "")
        self.assertEqual(ask.call_args[1].get("default"), "no")

    def test_starter_text_saved_when_confirmed(self):
        app = self._app(typed="Hello raid")
        self._run(app, "Raid", answers=[True])
        self.assertEqual(app.config_data["user_writing_presets"][0]["starter_text"],
                         "Hello raid")

    def test_no_starter_question_for_an_empty_or_long_input(self):
        for typed in ("", "x" * (plume.WRITING_PRESET_STARTER_MAX_CHARS + 1)):
            app = self._app(typed=typed)
            ask, *_ = self._run(app, "Raid")
            ask.assert_not_called()

    def test_failed_write_publishes_nothing(self):
        app = self._app()
        _ask, _info, err, _save = self._run(app, "Raid", save_ok=False)
        err.assert_called_once()
        self.assertEqual(app.config_data["user_writing_presets"], [])

    def test_delete_user_style(self):
        app = self._app(upsert([]), selected="Raid")
        with mock.patch.object(plume, "save_config"):
            app._delete_writing_preset()
        self.assertEqual(app.config_data["user_writing_presets"], [])
        self.assertEqual(app.style_var.get(), plume.WRITING_PRESET_PLACEHOLDER)

    def test_delete_builtin_is_refused_politely(self):
        app = self._app(upsert([]), selected="Warm friend")
        with mock.patch.object(plume, "save_config") as save:
            app._delete_writing_preset()
        save.assert_not_called()
        self.assertIn("Built-in", app.advisory.configure.call_args[1]["text"])
        self.assertEqual(len(app.config_data["user_writing_presets"]), 1)

    def test_delete_with_nothing_selected(self):
        app = self._app(upsert([]))
        with mock.patch.object(plume, "save_config") as save:
            app._delete_writing_preset()
        save.assert_not_called()


class TestLayoutWiring(unittest.TestCase):
    def test_style_controls_share_the_remember_row(self):
        src = (ROOT / "plume.py").read_text("utf-8")
        row = src.split("remember_row = ctk.CTkFrame(left", 1)[1][:2200]
        for text in ("self.style_menu", "Save\\u2026", "Delete",
                     "Remember tones and profile"):
            self.assertIn(text, row)
        self.assertIn("width=130", row)


class TestVersion(unittest.TestCase):
    def test_app_version(self):
        self.assertEqual(plume.APP_VERSION, "2.10")


if __name__ == "__main__":
    unittest.main()
