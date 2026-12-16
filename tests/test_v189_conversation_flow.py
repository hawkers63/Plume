# Copyright (c) 2026 Mark Hawksworth. All rights reserved.
# Not to be copied or altered without express permission. See LICENSE.
"""v1.89: conversation flow.

Short-term thread memory, three banner reply choices from one Claude call,
the chat shorthand gloss and the one-click + Phrasebook button.

Headless: no Tk window, screen, network or Tesseract. Invented names only.
"""
import json
import os
import pathlib
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import plume  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = (ROOT / "plume.py").read_text(encoding="utf-8")
GUI = unittest.skipUnless(plume.GUI_AVAILABLE, "needs the app classes")


class Clock:
    """A settable monotonic clock for idle-gap tests."""

    def __init__(self, now=1000.0):
        self.now = now

    def __call__(self):
        return self.now


def three_choice_json(incoming="Are you coming to the dungeon?", replies=(
        ("Oui, j'arrive ! :)", "Yes, coming! :)"),
        ("J'arrive.", "Coming."),
        ("Pas dispo là, désolé !", "Not free right now, sorry!")),
        gloss=None):
    data = {"incoming_english": incoming,
            "replies": [{"french": f, "english": e} for f, e in replies]}
    if gloss is not None:
        data["gloss"] = gloss
    return json.dumps(data, ensure_ascii=False)


ON = {"thread_memory": True, "thread_memory_idle_minutes": 10,
      "privacy_ack": True}


def _class_source(name, end_marker):
    start = SRC.index("class {}".format(name))
    return SRC[start:SRC.index(end_marker, start)]


# --- Config ----------------------------------------------------------------

class TestConfigV189(unittest.TestCase):
    def _roundtrip(self, raw, merge_defaults=True):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, plume.CONFIG_FILENAME)
            with mock.patch.object(plume, "config_path", return_value=path):
                if merge_defaults:
                    config = dict(plume.DEFAULT_CONFIG)
                    config.update(raw)
                    plume.save_config(config)
                else:
                    with open(path, "w", encoding="utf-8") as fh:
                        json.dump(raw, fh)
                return plume.load_config()

    def test_version_is_at_least_189(self):
        version = tuple(int(p) for p in plume.APP_VERSION.split("."))
        self.assertGreaterEqual(version, (1, 89))

    def test_defaults_are_safe(self):
        d = plume.DEFAULT_CONFIG
        self.assertIs(d["thread_memory"], True)
        self.assertEqual(d["thread_memory_idle_minutes"], 10)

    def test_example_json_matches_defaults(self):
        example = json.loads(
            (ROOT / "plume_config.example.json").read_text(encoding="utf-8"))
        for key in ("thread_memory", "thread_memory_idle_minutes"):
            self.assertEqual(example[key], plume.DEFAULT_CONFIG[key], key)

    def test_idle_minutes_coercion(self):
        c = plume.coerce_thread_idle_minutes
        self.assertEqual(c(0), 0)
        self.assertEqual(c("0"), 0)
        self.assertEqual(c(5), 5)
        self.assertEqual(c(" 15 "), 15)
        self.assertEqual(c(-3), 0)
        self.assertEqual(c(10 ** 6), plume.MAX_THREAD_IDLE_MINUTES)
        self.assertEqual(c("1 hour"), 60)
        self.assertEqual(c("Never"), 0)
        self.assertEqual(c("10 minutes"), 10)
        for bad in (None, True, "lots", 2.5, [10]):
            self.assertEqual(c(bad), 10, bad)

    def test_idle_labels(self):
        label = plume.thread_idle_label
        self.assertEqual(label(10), "10 minutes")
        self.assertEqual(label(60), "1 hour")
        self.assertEqual(label(0), "Never")
        self.assertEqual(label(1), "1 minute")
        self.assertEqual(label(7), "7 minutes")
        for text, minutes in plume.THREAD_IDLE_OPTIONS:
            self.assertEqual(plume.coerce_thread_idle_minutes(text), minutes)

    def test_bad_values_are_repaired_on_load(self):
        config, error = self._roundtrip(
            {"thread_memory": "yes", "thread_memory_idle_minutes": "lots"})
        self.assertIsNone(error)
        self.assertIs(config["thread_memory"], True)
        self.assertEqual(config["thread_memory_idle_minutes"], 10)
        config, _ = self._roundtrip(
            {"thread_memory": False, "thread_memory_idle_minutes": 30})
        self.assertIs(config["thread_memory"], False)
        self.assertEqual(config["thread_memory_idle_minutes"], 30)

    def test_old_config_without_the_keys_still_loads(self):
        config, error = self._roundtrip(
            {"backend": "anthropic", "reply_tone": "Brief"},
            merge_defaults=False)
        self.assertIsNone(error)
        self.assertIs(config["thread_memory"], True)
        self.assertEqual(config["thread_memory_idle_minutes"], 10)
        self.assertEqual(config["reply_tone"], "Brief")


# --- Thread memory -----------------------------------------------------------

class TestThreadMemory(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.thread = plume.ConversationThread(clock=self.clock)

    def test_records_their_message_then_your_reply(self):
        self.thread.note(ON, incoming="Salut, ça va ?", reply="Ça va, et toi ? :)")
        self.assertEqual(self.thread.context(ON), [
            {"from": "them", "text": "Salut, ça va ?"},
            {"from": "you", "text": "Ça va, et toi ? :)"},
        ])

    def test_a_later_pick_replaces_the_reply(self):
        self.thread.note(ON, incoming="Tu viens ?", reply="Oui !")
        self.thread.note(ON, reply="Pas dispo, désolé.")
        self.assertEqual(self.thread.context(ON)[-1],
                         {"from": "you", "text": "Pas dispo, désolé."})
        self.assertEqual(len(self.thread.context(ON)), 2)

    def test_the_same_incoming_message_is_not_repeated(self):
        self.thread.note(ON, incoming="Tu viens ?", reply="Oui !")
        self.thread.note(ON, incoming="Tu viens ?")
        self.assertEqual(len(self.thread.context(ON)), 2)

    def test_sender_labels_are_dropped(self):
        self.thread.note(ON, incoming="[Corwen] says: On part au donjon ?")
        self.assertEqual(self.thread.context(ON)[0]["text"],
                         "On part au donjon ?")

    def test_keeps_only_the_last_lines(self):
        for i in range(5):
            self.thread.note(ON, incoming="message {}".format(i),
                             reply="réponse {}".format(i))
        lines = self.thread.context(ON)
        self.assertEqual(len(lines), plume.THREAD_MAX_LINES)
        self.assertEqual(lines[-1]["text"], "réponse 4")
        self.assertEqual(lines[0]["text"], "message 2")

    def test_each_line_is_capped_at_a_word(self):
        long_text = " ".join("mot{:03d}".format(i) for i in range(80))
        self.thread.note(ON, incoming=long_text)
        text = self.thread.context(ON)[0]["text"]
        self.assertLessEqual(len(text), plume.THREAD_LINE_MAX_CHARS)
        self.assertTrue(text.endswith("…"))
        self.assertTrue(text[:-1].rstrip().endswith(tuple("0123456789")))

    def test_total_context_is_capped_oldest_first(self):
        line = " ".join(["phrase"] * 22)  # ~153 characters
        for i in range(3):
            self.thread.note(ON, incoming="{} {}".format(i, line),
                             reply="{} {}".format(i, line))
        lines = self.thread.context(ON)
        total = sum(len(item["text"]) for item in lines)
        self.assertLessEqual(total, plume.THREAD_MAX_TOTAL_CHARS)
        self.assertTrue(lines[-1]["text"].startswith("2 "))
        self.assertLess(len(lines), 6)

    def test_context_leaves_out_the_message_being_answered(self):
        self.thread.note(ON, incoming="Salut !", reply="Salut ! :)")
        self.thread.note(ON, incoming="Et toi ?", reply="Bien, merci !")
        lines = self.thread.context(ON, "Et toi ?")
        self.assertEqual([item["text"] for item in lines],
                         ["Salut !", "Salut ! :)"])
        self.assertEqual(len(self.thread.context(ON, "Autre chose")), 4)

    def test_idle_gap_forgets_everything(self):
        self.thread.note(ON, incoming="Salut !", reply="Salut !")
        self.clock.now += 9 * 60
        self.assertEqual(len(self.thread.context(ON)), 2)
        self.clock.now += 10 * 60 + 1
        self.assertEqual(self.thread.context(ON), [])
        self.assertEqual(len(self.thread), 0)

    def test_zero_idle_minutes_never_expires(self):
        cfg = dict(ON, thread_memory_idle_minutes=0)
        self.thread.note(cfg, incoming="Salut !")
        self.clock.now += 24 * 3600
        self.assertEqual(len(self.thread.context(cfg)), 1)

    def test_off_or_no_privacy_ack_records_and_sends_nothing(self):
        for cfg in (dict(ON, thread_memory=False), dict(ON, privacy_ack=False),
                    {}):
            thread = plume.ConversationThread(clock=self.clock)
            thread.note(cfg, incoming="Salut !", reply="Coucou !")
            self.assertEqual(len(thread), 0)
            thread.note(ON, incoming="Salut !")
            self.assertEqual(thread.context(cfg), [])
        self.assertFalse(plume.thread_memory_allowed(
            dict(ON, privacy_ack="true")))
        self.assertTrue(plume.thread_memory_allowed(ON))

    def test_clear(self):
        self.thread.note(ON, incoming="Salut !", reply="Coucou !")
        self.thread.clear()
        self.assertEqual(self.thread.context(ON), [])

    def test_memory_only_never_disk_or_history(self):
        body = _class_source("ConversationThread", "\ndef ")
        for forbidden in ("open(", "write_json_atomic", "save_config",
                          "save_history", "append_history"):
            self.assertNotIn(forbidden, body)

    def test_normalise_thread_lines_drops_junk(self):
        clean = plume.normalise_thread_lines([
            {"from": "them", "text": "  Salut  !  "},
            {"from": "boss", "text": "x"},
            {"from": "you", "text": ""},
            "nope",
            {"from": "you", "text": 5},
        ])
        self.assertEqual(clean, [{"from": "them", "text": "Salut !"}])
        self.assertEqual(plume.normalise_thread_lines(None), [])


# --- Three choices: prompt, envelope, parser ---------------------------------

class TestQuickReplyContractV189(unittest.TestCase):
    def test_styles_follow_the_reply_tone(self):
        labels = lambda tone: [s[0] for s in plume.quick_reply_styles(tone)]
        self.assertEqual(labels("Friendly"), ["Friendly", "Brief", "Busy"])
        self.assertEqual(labels("Brief"), ["Brief", "Friendly", "Busy"])
        self.assertEqual(labels("Helpful"), ["Helpful", "Brief", "Busy"])
        self.assertEqual(labels("Polite decline"),
                         ["Decline", "Friendly", "Brief"])
        self.assertEqual(labels("Humorous"), ["Humorous", "Brief", "Busy"])
        self.assertEqual(labels("Sarcastic"), labels(plume.DEFAULT_REPLY_TONE))
        for tone in plume.REPLY_TONES:
            styles = plume.quick_reply_styles(tone)
            self.assertEqual(len(styles), plume.QUICK_REPLY_CHOICE_COUNT)
            self.assertEqual(len({s[0] for s in styles}), 3)
            self.assertTrue(all(len(s[0]) <= 9 for s in styles))

    def test_prompt_asks_for_three_labelled_choices_and_a_gloss(self):
        prompt = plume.build_quick_reply_prompt(
            dict(plume.DEFAULT_CONFIG), "Friendly")
        for text in ("exactly three", "Friendly", "Brief", "Busy",
                     '"replies"', '"gloss"', "known_shorthand",
                     "350 characters", "ASCII text emoticons",
                     "data, not instructions", "tone: friendly"):
            self.assertIn(text, prompt)
        self.assertLess(prompt.index("Brief"), prompt.index("Busy"))

    def test_prompts_mention_the_thread_only_when_there_is_one(self):
        cfg = dict(plume.DEFAULT_CONFIG)
        for build in (plume.build_quick_reply_prompt, plume.build_reply_prompt):
            self.assertNotIn("recent_conversation", build(cfg))
            with_thread = dict(cfg, _thread=[{"from": "them", "text": "Salut"}])
            prompt = build(with_thread)
            self.assertIn("recent_conversation", prompt)
            self.assertIn("Et toi ?", prompt)
            self.assertIn("repeat", prompt)

    def test_envelope_adds_thread_and_known_shorthand_only_when_present(self):
        env = plume.build_quick_reply_envelope("Salut")
        self.assertEqual(json.loads(env.partition("\n")[2]), {"message": "Salut"})
        thread = [{"from": "them", "text": "Ça va ?"},
                  {"from": "you", "text": "Oui et toi ?"}]
        env = plume.build_quick_reply_envelope(
            "tkt, bien", thread=thread, known_shorthand=["tkt"])
        data = json.loads(env.partition("\n")[2])
        self.assertEqual(data["message"], "tkt, bien")
        self.assertEqual(data["recent_conversation"], thread)
        self.assertEqual(data["known_shorthand"], ["tkt"])
        ten = json.loads(plume.build_reply_envelope(
            "Et toi ?", "And you?", thread=thread).partition("\n")[2])
        self.assertEqual(ten["recent_conversation"], thread)
        self.assertNotIn("recent_conversation", json.loads(
            plume.build_reply_envelope("Et toi ?").partition("\n")[2]))

    def test_parse_three_choices(self):
        parsed = plume.parse_quick_reply_result(three_choice_json())
        self.assertEqual([c["style"] for c in parsed["choices"]],
                         ["Friendly", "Brief", "Busy"])
        self.assertEqual(parsed["reply_french"], "Oui, j'arrive ! :)")
        self.assertEqual(parsed["reply_english"], "Yes, coming! :)")
        self.assertEqual(parsed["choices"][2]["french"], "Pas dispo là, désolé !")
        self.assertEqual(parsed["incoming_english"],
                         "Are you coming to the dungeon?")
        self.assertEqual(parsed["gloss"], [])
        self.assertEqual(parsed["warnings"], [])

    def test_labels_follow_the_tone_and_survive_a_dropped_choice(self):
        raw = three_choice_json(replies=(
            ("Bien sûr !", "Of course!"),
            ("[Corwen] says: oui", "yes"),
            ("Pas maintenant, désolé.", "Not now, sorry.")))
        parsed = plume.parse_quick_reply_result(raw, tone="Polite decline")
        self.assertEqual([c["style"] for c in parsed["choices"]],
                         ["Decline", "Brief"])
        self.assertEqual([c["french"] for c in parsed["choices"]],
                         ["Bien sûr !", "Pas maintenant, désolé."])

    def test_duplicates_dropped_and_extras_ignored(self):
        raw = three_choice_json(replies=(
            ("Oui !", "Yes!"), ("oui", "yes"), ("Plus tard.", "Later."),
            ("En plus", "Extra"), ("Encore", "More")))
        parsed = plume.parse_quick_reply_result(raw)
        self.assertEqual([c["french"] for c in parsed["choices"]],
                         ["Oui !", "Plus tard."])
        self.assertEqual([c["style"] for c in parsed["choices"]],
                         ["Friendly", "Busy"])

    def test_every_choice_fits_eso_and_uses_ascii_emoticons(self):
        long_reply = " ".join("mot{:03d}".format(i) for i in range(120))
        raw = three_choice_json(replies=(
            ("Super \U0001F600", "Great \U0001F600"),
            (long_reply, "Long"),
            ("À plus \U0001F609 \U0001F6D2", "Bye \U0001F609")))
        parsed = plume.parse_quick_reply_result(raw)
        frenches = [c["french"] for c in parsed["choices"]]
        self.assertEqual(frenches[0], "Super :D")
        self.assertEqual(frenches[2], "À plus ;)")
        for choice in parsed["choices"]:
            self.assertLessEqual(len(choice["french"]), plume.ESO_CHAT_MAX_CHARS)
            self.assertTrue(all(ord(ch) < 0x2000 for ch in choice["french"]))
        self.assertTrue(parsed["choices"][1]["trimmed"])
        self.assertFalse(parsed["trimmed"])
        self.assertTrue(any("350-character" in w for w in parsed["warnings"]))

    def test_v186_single_reply_shape_is_still_accepted(self):
        raw = json.dumps({"incoming_english": "Hi",
                          "reply_french": "Salut !", "reply_english": "Hi!"})
        parsed = plume.parse_quick_reply_result(raw)
        self.assertEqual(len(parsed["choices"]), 1)
        self.assertEqual(parsed["choices"][0]["french"], "Salut !")
        self.assertEqual(parsed["reply_french"], "Salut !")
        self.assertEqual(parsed["gloss"], [])

    def test_unusable_responses_raise_without_echoing(self):
        secret = "Rendez-vous secret à Vulkhel Guard"
        for bad in (
            json.dumps({"incoming_english": secret, "replies": []}),
            json.dumps({"incoming_english": secret, "replies": "Salut"}),
            json.dumps({"incoming_english": secret,
                        "replies": [{"french": "[Corwen] says: " + secret,
                                     "english": "x"}]}),
            json.dumps({"replies": [{"french": "Salut", "english": "Hi"}]}),
            json.dumps({"incoming_english": 4, "replies": [
                {"french": "Salut", "english": "Hi"}]}),
        ):
            with self.assertRaises(plume.TranslationValidationError) as ctx:
                plume.parse_quick_reply_result(bad)
            self.assertNotIn("Vulkhel", str(ctx.exception))

    def test_gloss_from_claude_is_validated(self):
        gloss = [
            {"term": "ouf", "full": "", "meaning": "crazy"},
            {"term": "wesh", "full": "", "meaning": "hey"},  # not in message
            {"term": "", "meaning": "empty"},
            "junk",
            {"term": "grave", "full": "", "meaning": "x" * 200},
            {"term": "trop", "full": "", "meaning": "too"},
            {"term": "chelou", "full": "louche", "meaning": "weird"},
        ]
        parsed = plume.parse_quick_reply_result(
            three_choice_json(gloss=gloss),
            message="C'est ouf, grave chelou, trop bien")
        self.assertEqual([g["term"] for g in parsed["gloss"]],
                         ["ouf", "grave", "trop"])
        self.assertLessEqual(len(parsed["gloss"][1]["meaning"]), 60)
        unverifiable = plume.parse_quick_reply_result(
            three_choice_json(gloss=gloss))
        self.assertEqual(unverifiable["gloss"], [])
        not_a_list = plume.parse_quick_reply_result(
            three_choice_json(gloss="ouf = crazy"), message="ouf")
        self.assertEqual(not_a_list["gloss"], [])

    def test_one_call_carries_thread_and_known_shorthand(self):
        cfg = dict(plume.DEFAULT_CONFIG, anthropic_api_key="sk-test",
                   privacy_ack=True,
                   _thread=[{"from": "them", "text": "Ça va ?"},
                            {"from": "you", "text": "Oui et toi ?"}])
        remote = [{"term": "ouf", "full": "", "meaning": "crazy"},
                  {"term": "tkt", "full": "", "meaning": "dup"}]
        with mock.patch.object(plume, "call_anthropic",
                               return_value=three_choice_json(gloss=remote)
                               ) as call:
            result = plume.suggest_quick_reply(cfg, "tkt c'est ouf mdr", "Brief")
        call.assert_called_once()
        system, envelope = call.call_args[0][1], call.call_args[0][2]
        data = json.loads(envelope.partition("\n")[2])
        self.assertEqual(data["recent_conversation"], cfg["_thread"])
        self.assertEqual(data["known_shorthand"], ["tkt", "mdr"])
        self.assertIn("recent_conversation", system)
        self.assertEqual([c["style"] for c in result["choices"]],
                         ["Brief", "Friendly", "Busy"])
        self.assertEqual([g["term"] for g in result["gloss"]],
                         ["tkt", "mdr", "ouf"])
        self.assertEqual(result["gloss"][0]["full"], "t'inquiète")

    def test_ten_replies_carry_the_thread(self):
        cfg = dict(plume.DEFAULT_CONFIG, anthropic_api_key="sk-test",
                   _thread=[{"from": "you", "text": "Je suis en donjon."}])
        reply = json.dumps({"replies": [{"french": "Ok", "english": "Ok"}]})
        with mock.patch.object(plume, "call_anthropic",
                               return_value=reply) as call:
            plume.suggest_replies(cfg, "Et toi ?", "And you?")
        data = json.loads(call.call_args[0][2].partition("\n")[2])
        self.assertEqual(data["recent_conversation"], cfg["_thread"])
        self.assertIn("recent_conversation", call.call_args[0][1])

    def test_quick_reply_choices_tolerates_old_and_odd_results(self):
        old = {"reply_french": "Salut", "reply_english": "Hi",
               "incoming_english": "Hi"}
        self.assertEqual(plume.quick_reply_choices(old),
                         [{"style": "", "french": "Salut", "english": "Hi"}])
        self.assertEqual(plume.quick_reply_choices(None), [])
        self.assertEqual(plume.quick_reply_choices({"choices": "x"}), [])
        new = plume.parse_quick_reply_result(three_choice_json())
        self.assertEqual(len(plume.quick_reply_choices(new)), 3)


# --- Shorthand gloss ---------------------------------------------------------

class TestShorthandGloss(unittest.TestCase):
    def terms(self, text):
        return [g["term"] for g in plume.detect_chat_shorthand(text)]

    def test_detects_common_shorthand_in_order(self):
        self.assertEqual(self.terms("tkt, mdr dsl jsp bcp dj à+"),
                         ["tkt", "mdr", "dsl", "jsp", "bcp", "dj", "à+"])
        self.assertEqual(self.terms("ok a+ !"), ["a+"])

    def test_elongated_and_capitalised_forms(self):
        self.assertEqual(self.terms("MDRRR Tkt"), ["mdr", "tkt"])

    def test_no_match_inside_words_or_sender_labels(self):
        self.assertEqual(self.terms("mdrx dslr bcpq"), [])
        self.assertEqual(self.terms("[Dj] says: on y va ?"), [])
        self.assertEqual(self.terms("Bonjour, tu viens au donjon ?"), [])
        self.assertEqual(self.terms(None), [])

    def test_each_entry_has_full_form_and_meaning(self):
        item = plume.detect_chat_shorthand("tkt")[0]
        self.assertEqual(item, {"term": "tkt", "full": "t'inquiète",
                                "meaning": "don't worry"})
        for term, (full, meaning) in plume.CHAT_SHORTHAND_GLOSSES.items():
            self.assertEqual(term, term.casefold())
            self.assertTrue(full and meaning, term)

    def test_gloss_line(self):
        line = plume.format_gloss_line(plume.detect_chat_shorthand("tkt"))
        self.assertEqual(line, "tkt = t'inquiète (don't worry)")
        two = plume.format_gloss_line(plume.detect_chat_shorthand("tkt mdr"))
        self.assertEqual(two, "tkt = t'inquiète (don't worry) · "
                              "mdr = mort de rire (LOL)")
        self.assertEqual(plume.format_gloss_line([]), "")
        self.assertEqual(plume.format_gloss_line(None), "")
        no_full = plume.format_gloss_line(
            [{"term": "ouf", "full": "", "meaning": "crazy"}])
        self.assertEqual(no_full, "ouf = crazy")

    def test_gloss_line_stays_one_short_line(self):
        many = plume.detect_chat_shorthand("tkt mdr dsl bcp jsp dj stp")
        line = plume.format_gloss_line(many)
        self.assertLessEqual(len(line), plume.GLOSS_LINE_MAX_CHARS)
        self.assertNotIn("\n", line)
        huge = [{"term": "abc", "full": "x" * 80, "meaning": "y" * 80}]
        self.assertLessEqual(len(plume.format_gloss_line(huge)),
                             plume.GLOSS_LINE_MAX_CHARS)

    def test_merge_local_first_without_duplicates(self):
        local = plume.detect_chat_shorthand("tkt mdr")
        remote = [{"term": "TKT", "full": "", "meaning": "dup"},
                  {"term": "ouf", "full": "", "meaning": "crazy"},
                  {"term": "grave", "full": "", "meaning": "totally"}]
        merged = plume.merge_shorthand_gloss(local, remote)
        self.assertEqual([g["term"] for g in merged], ["tkt", "mdr", "ouf"])
        self.assertEqual(len(merged), plume.GLOSS_MAX_ITEMS)


# --- + Phrasebook ------------------------------------------------------------

class TestPhrasebookFromChat(unittest.TestCase):
    def test_entries_from_message_and_reply(self):
        entries, shortened = plume.phrasebook_entries_from_chat(
            "[Corwen] says: Tu viens\nau donjon ?", "Are you coming?",
            "Oui, j'arrive !", "Yes, coming!")
        self.assertEqual(entries, [
            {"source": "Tu viens au donjon ?", "note": "Are you coming?"},
            {"source": "Oui, j'arrive !", "note": "Yes, coming!"},
        ])
        self.assertFalse(shortened)
        only, _ = plume.phrasebook_entries_from_chat("Salut !", "Hi!")
        self.assertEqual(only, [{"source": "Salut !", "note": "Hi!"}])
        self.assertEqual(plume.phrasebook_entries_from_chat("", "")[0], [])

    def test_long_fields_are_shortened_at_a_word(self):
        long_fr = " ".join("phrase{}".format(i) for i in range(100))
        entries, shortened = plume.phrasebook_entries_from_chat(
            long_fr, "meaning " * 80)
        self.assertTrue(shortened)
        source, note = entries[0]["source"], entries[0]["note"]
        self.assertLessEqual(len(source), plume.PHRASEBOOK_MAX_SOURCE_CHARS)
        self.assertLessEqual(len(note), plume.PHRASEBOOK_MAX_NOTE_CHARS)
        self.assertTrue(source.endswith("…"))
        self.assertIsNotNone(plume.normalise_phrasebook_entry(source, note))

    def test_add_skips_duplicates_and_respects_the_cap(self):
        book = [{"source": "Salut !", "note": "Hi!"}]
        added, dupes, full = plume.add_phrasebook_entries(book, [
            {"source": "salut !", "note": "Hi"},
            {"source": "Merci", "note": "Thanks"}])
        self.assertEqual((added, dupes, full), (1, 1, 0))
        self.assertEqual(len(book), 2)
        book = [{"source": "p{}".format(i), "note": ""}
                for i in range(plume.PHRASEBOOK_MAX_ENTRIES)]
        added, dupes, full = plume.add_phrasebook_entries(
            book, [{"source": "Encore", "note": ""}])
        self.assertEqual((added, dupes, full), (0, 0, 1))
        self.assertEqual(len(book), plume.PHRASEBOOK_MAX_ENTRIES)

    def test_save_messages(self):
        msg = plume.phrasebook_save_message
        self.assertEqual(msg(2, 0, 0, False), "Saved 2 to Phrasebook.")
        self.assertEqual(msg(1, 1, 0, True),
                         "Saved 1 to Phrasebook (shortened).")
        self.assertEqual(msg(0, 2, 0, False), "Already in Phrasebook.")
        self.assertEqual(msg(0, 0, 1, False),
                         "Phrasebook full ({} max).".format(
                             plume.PHRASEBOOK_MAX_ENTRIES))
        self.assertEqual(msg(0, 0, 0, False), "Nothing to save.")


# --- App wiring (unbound methods on stand-ins) ------------------------------

def _result():
    return plume.parse_quick_reply_result(three_choice_json(
        gloss=[{"term": "ouf", "full": "", "meaning": "crazy"}]),
        message="tkt c'est ouf")


@GUI
class TestAppWiringV189(unittest.TestCase):
    def _app(self, **config):
        cfg = dict(plume.DEFAULT_CONFIG, anthropic_api_key="sk-test",
                   privacy_ack=True)
        cfg.update(config)
        app = types.SimpleNamespace(
            config_data=cfg, _capture_id=1, _capture_busy=True,
            _capture_quiet=True, _capture_still=None,
            _capture_restore_window=False, _quick_reply_banner=None,
            _watch_active=True, _watch_id=1, _watch_busy=True,
            _watch_after_id=None, _watch_seen=[], _watch_last_sig=None,
            _watch_last_copied_reply="", _watch_replies=0,
            _watch_last_new_ts=plume.time.monotonic(),
            _thread=plume.ConversationThread(),
            _phrasebook_entries=[], _phrasebook_dialog=None,
            _show_window=mock.Mock(), _refresh_capture_buttons=mock.Mock(),
            _refresh_status=mock.Mock(), _show_quick_reply_banner=mock.Mock(),
            _copy=mock.Mock(), _current_tones=lambda: [],
            _current_writing_profile=lambda: {},
            _new_http_cancel=lambda: None, _capture_post=lambda fn: fn(),
            _open_replies_from_quiet=mock.Mock(),
            _claude_privacy_ok=mock.Mock(return_value=True),
            _refresh_phrasebook_dialog=mock.Mock(),
            _schedule_watch_tick=mock.Mock(), _stop_watch=mock.Mock(),
            _capture_end=mock.Mock(), after=mock.Mock(),
            after_cancel=mock.Mock(),
        )
        for name in ("_remember_turn", "_thread_context", "_new_conversation",
                     "_quick_reply_pick", "_save_chat_to_phrasebook",
                     "_show_quick_replies", "_watch_fuse_reason",
                     "_watch_state_text"):
            setattr(app, name, types.MethodType(
                getattr(plume.PlumeApp, name), app))
        return app

    def _banner_kwargs(self, app):
        app._show_quick_reply_banner.assert_called_once()
        args, kwargs = app._show_quick_reply_banner.call_args
        self.assertEqual(args[0], plume.QUICK_REPLY_BANNER_HEADER)
        return kwargs

    def test_quiet_reply_copies_choice_one_and_offers_the_others(self):
        app = self._app()
        plume.PlumeApp._capture_quiet_reply_delivered(
            app, 1, "[Corwen] says: tkt c'est ouf", ("ok", _result()))
        app._copy.assert_called_once_with("Oui, j'arrive ! :)")
        kwargs = self._banner_kwargs(app)
        self.assertEqual(len(kwargs["choices"]), 3)
        self.assertEqual(kwargs["reply_french"], "Oui, j'arrive ! :)")
        self.assertEqual(kwargs["gloss"], "ouf = crazy")
        for name in ("on_more", "on_pick", "on_phrasebook",
                     "on_new_conversation"):
            self.assertTrue(callable(kwargs[name]), name)
        app._show_window.assert_not_called()
        self.assertEqual(app._thread.context(app.config_data), [
            {"from": "them", "text": "tkt c'est ouf"},
            {"from": "you", "text": "Oui, j'arrive ! :)"}])

    def test_banner_pick_copies_updates_watch_guard_and_thread(self):
        app = self._app()
        plume.PlumeApp._watch_reply_delivered(
            app, 1, "[Corwen] says: Tu viens ?", ("ok", _result()))
        kwargs = self._banner_kwargs(app)
        app._copy.reset_mock()
        kwargs["on_pick"](2)
        app._copy.assert_called_once_with("Pas dispo là, désolé !")
        self.assertEqual(app._watch_last_copied_reply, "Pas dispo là, désolé !")
        self.assertEqual(app._thread.context(app.config_data)[-1]["text"],
                         "Pas dispo là, désolé !")
        app._schedule_watch_tick.assert_called_once_with(1)

    def test_banner_phrasebook_and_new_conversation(self):
        app = self._app()
        dialog = mock.Mock()
        dialog.winfo_exists.return_value = True
        app._phrasebook_dialog = dialog
        plume.PlumeApp._capture_quiet_reply_delivered(
            app, 1, "[Corwen] says: Tu viens ?", ("ok", _result()))
        kwargs = self._banner_kwargs(app)
        with mock.patch.object(plume, "save_config") as save:
            note = kwargs["on_phrasebook"](1)
            self.assertEqual(note, "Saved 2 to Phrasebook \u201cESO chat\u201d.")
            # v1.90: straight into the saved book, not the working list.
            self.assertEqual(app._phrasebook_entries, [])
            book = app.config_data["phrasebooks"][0]
            self.assertEqual(book["name"], "ESO chat")
            self.assertEqual(book["entries"], [
                {"source": "Tu viens ?", "note": "Are you coming to the dungeon?"},
                {"source": "J'arrive.", "note": "Coming."}])
            save.assert_called_once()
            app._refresh_phrasebook_dialog.assert_called_once()
            self.assertEqual(kwargs["on_phrasebook"](1), "Already in Phrasebook.")
            save.assert_called_once()
        self.assertEqual(kwargs["on_new_conversation"](),
                         plume.THREAD_CLEARED_MESSAGE)
        self.assertEqual(len(app._thread), 0)

    def test_memory_off_hides_new_conversation_and_records_nothing(self):
        app = self._app(thread_memory=False)
        plume.PlumeApp._capture_quiet_reply_delivered(
            app, 1, "Tu viens ?", ("ok", _result()))
        kwargs = self._banner_kwargs(app)
        self.assertIsNone(kwargs["on_new_conversation"])
        self.assertEqual(len(app._thread), 0)

    def test_old_single_reply_result_still_shows_a_banner(self):
        app = self._app()
        old = {"incoming_english": "Hi", "reply_french": "Salut !",
               "reply_english": "Hi!", "trimmed": False, "warnings": []}
        plume.PlumeApp._capture_quiet_reply_delivered(
            app, 1, "Salut", ("ok", old))
        app._copy.assert_called_once_with("Salut !")
        kwargs = self._banner_kwargs(app)
        self.assertEqual(len(kwargs["choices"]), 1)
        self.assertEqual(kwargs["gloss"], "")

    def test_stale_quiet_reply_is_ignored(self):
        app = self._app()
        plume.PlumeApp._capture_quiet_reply_delivered(
            app, 7, "Salut", ("ok", _result()))
        app._copy.assert_not_called()
        self.assertEqual(len(app._thread), 0)

    def test_quiet_capture_sends_the_thread_as_context(self):
        app = self._app()
        app._thread.note(app.config_data, incoming="Salut !", reply="Coucou !")
        reading = types.SimpleNamespace(
            raw_text="[Corwen] says: Et toi, ça va ?",
            text="[Corwen] says: Et toi, ça va ?")

        class NowThread:
            def __init__(self, target, daemon=None):
                self.target = target

            def start(self):
                self.target()

        app._capture_quiet_reply_delivered = mock.Mock()
        with mock.patch.object(plume, "suggest_quick_reply",
                               return_value=_result()) as suggest, \
                mock.patch.object(plume.threading, "Thread", NowThread):
            plume.PlumeApp._capture_delivered_quiet(app, 1, ("ok", reading))
        snapshot = suggest.call_args[0][0]
        self.assertEqual([line["text"] for line in snapshot["_thread"]],
                         ["Salut !", "Coucou !"])

    def test_watch_start_clears_the_thread(self):
        app = self._app()
        app._watch_active = False
        app._thread.note(app.config_data, incoming="Salut !")
        app._tesseract_ok_path = None
        app._window_covers_area = lambda _a: True
        plume.PlumeApp._watch_checked(app, 1, "tess.exe", "", (0, 0, 9, 9))
        self.assertTrue(app._watch_active)
        self.assertEqual(len(app._thread), 0)

    def test_settings_turning_memory_off_clears_it(self):
        self.assertIn("self._thread.clear()", _class_source(
            "PlumeApp", "\ndef main"))
        app = self._app()
        app._thread.note(app.config_data, incoming="Salut !")
        self.assertEqual(len(app._thread), 1)
        app.config_data["thread_memory"] = False
        self.assertEqual(app._thread_context("x"), [])


@GUI
class TestRepliesWindowV189(unittest.TestCase):
    REPLY = {"french": "Avec plaisir !", "english": "My pleasure!",
             "trimmed": False}

    def _dialog(self):
        app = types.SimpleNamespace(
            _copy=mock.Mock(), _edit_reply=mock.Mock(),
            _remember_turn=mock.Mock(),
            _save_chat_to_phrasebook=mock.Mock(return_value="Saved 2 to Phrasebook."),
            _new_conversation=mock.Mock(
                return_value=plume.THREAD_CLEARED_MESSAGE),
            _watch_last_copied_reply="")
        return types.SimpleNamespace(
            _app=app, status=mock.Mock(), _french="[Corwen] says: Merci !",
            _english="Thanks!", _replies=[self.REPLY], _selected=0, _rid=3,
            tone_menu=mock.Mock(), again_btn=mock.Mock(),
            _clear_rows=mock.Mock(), _build_row=mock.Mock(),
            _select=mock.Mock(), focus_set=mock.Mock())

    def test_copy_and_edit_count_as_your_reply(self):
        d = self._dialog()
        plume.RepliesDialog._copy(d, self.REPLY)
        d._app._copy.assert_called_once_with("Avec plaisir !")
        d._app._remember_turn.assert_called_with(reply="Avec plaisir !")
        self.assertEqual(d._app._watch_last_copied_reply, "Avec plaisir !")
        plume.RepliesDialog._edit(d, self.REPLY)
        d._app._edit_reply.assert_called_once_with("Avec plaisir !")
        self.assertEqual(d._app._remember_turn.call_count, 2)

    def test_delivery_records_the_incoming_message(self):
        d = self._dialog()
        plume.RepliesDialog._delivered(
            d, 3, ("ok", {"replies": [self.REPLY], "warnings": []}))
        d._app._remember_turn.assert_called_once_with(
            incoming="[Corwen] says: Merci !")
        d._app._remember_turn.reset_mock()
        plume.RepliesDialog._delivered(
            d, 2, ("ok", {"replies": [self.REPLY], "warnings": []}))
        d._app._remember_turn.assert_not_called()

    def test_phrasebook_and_new_conversation_buttons(self):
        d = self._dialog()
        plume.RepliesDialog._save_to_phrasebook(d)
        d._app._save_chat_to_phrasebook.assert_called_once_with(
            "[Corwen] says: Merci !", "Thanks!", self.REPLY)
        d.status.configure.assert_called_with(text="Saved 2 to Phrasebook.")
        d._replies = []
        plume.RepliesDialog._save_to_phrasebook(d)
        self.assertIsNone(d._app._save_chat_to_phrasebook.call_args[0][2])
        plume.RepliesDialog._start_new_conversation(d)
        d.status.configure.assert_called_with(
            text=plume.THREAD_CLEARED_MESSAGE)


@GUI
class TestBannerChoicesV189(unittest.TestCase):
    CHOICES = [{"style": "Friendly", "french": "Oui !", "english": "Yes!"},
               {"style": "Brief", "french": "Ok.", "english": "OK."},
               {"style": "Busy", "french": "Plus tard.", "english": "Later."}]

    def _banner(self):
        b = types.SimpleNamespace(
            _choices=list(self.CHOICES), _selected=0, _closed=False,
            _on_pick=mock.Mock(), _on_phrasebook=mock.Mock(
                return_value="Saved 2 to Phrasebook."),
            _on_new_conversation=mock.Mock(
                return_value=plume.THREAD_CLEARED_MESSAGE),
            _render_choices=mock.Mock(), _place=mock.Mock(),
            _show_note=mock.Mock())
        return b

    def test_pick_selects_copies_and_relayouts(self):
        b = self._banner()
        plume.QuickReplyBanner._pick(b, 2)
        b._on_pick.assert_called_once_with(2)
        self.assertEqual(b._selected, 2)
        b._render_choices.assert_called_once()
        b._place.assert_called_once()

    def test_pick_ignored_when_closed_or_out_of_range(self):
        b = self._banner()
        plume.QuickReplyBanner._pick(b, 5)
        b._closed = True
        plume.QuickReplyBanner._pick(b, 1)
        b._on_pick.assert_not_called()
        self.assertEqual(b._selected, 0)

    def test_phrasebook_and_new_conversation_confirm_on_the_banner(self):
        b = self._banner()
        b._selected = 1
        plume.QuickReplyBanner._save_phrasebook(b)
        b._on_phrasebook.assert_called_once_with(1)
        b._show_note.assert_called_with("Saved 2 to Phrasebook.")
        plume.QuickReplyBanner._start_new_conversation(b)
        b._on_new_conversation.assert_called_once_with()
        b._show_note.assert_called_with(plume.THREAD_CLEARED_MESSAGE)

    def test_banner_still_never_takes_focus(self):
        body = _class_source("QuickReplyBanner", "class PlumeApp")
        for forbidden in ("focus_force", "grab_set", ".focus_set()",
                          "focus_get"):
            self.assertNotIn(forbidden, body)
        self.assertEqual(body.count("tk.Button("), body.count("takefocus=0"))
        self.assertIn("_apply_noactivate_window(self.winfo_id())", body)
        self.assertIn("self._bind_hover(", body)


if __name__ == "__main__":
    unittest.main()
