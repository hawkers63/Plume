# Copyright (c) 2026 Mark Hawksworth. All rights reserved.
# Not to be copied or altered without express permission. See LICENSE.
"""v1.96: backend retries and the Watch circuit cooldown.

BadStatusLine and ResponseNotReady are retried; Retry-After accepts decimal
seconds and retry-after-ms with a little jitter; the Ollama model list is
capped and retried; a per-backend circuit cooldown makes Watch wait quietly
during an outage (a manual Translate or Quick compose is never held back);
Quick compose and Watch show retry progress.

Headless: no network (urlopen is faked), no real sleeping, no Tk window except
where a test says so.
"""
import email.utils
import http.client
import io
import pathlib
import sys
import threading
import time
import types
import unittest
import urllib.error
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import plume  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = (ROOT / "plume.py").read_text(encoding="utf-8")
GUI = unittest.skipUnless(plume.GUI_AVAILABLE, "needs the app classes")


def headers(**items):
    message = http.client.HTTPMessage()
    for key, value in items.items():
        message[key.replace("_", "-")] = value
    return message


def http_error(code, **hdrs):
    return urllib.error.HTTPError("https://x", code, "err", headers(**hdrs),
                                  io.BytesIO(b""))


class Resp:
    def __init__(self, body=b'{"ok": true}'):
        self.body = body

    def read(self, size=-1):
        return self.body if size < 0 else self.body[:size]

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


def post(sequence, **kwargs):
    """_http_post_json against a scripted urlopen; sleeping is faked."""
    kwargs.setdefault("max_attempts", 4)
    items = iter(sequence)

    def fake(*_a, **_k):
        item = next(items)
        if isinstance(item, BaseException):
            raise item
        return item

    with mock.patch.object(plume.urllib.request, "urlopen", side_effect=fake), \
            mock.patch.object(plume.time, "sleep") as sleep:
        try:
            return plume._http_post_json(
                "https://x", {}, {}, 5, **kwargs), sleep
        except plume.BackendError as exc:
            exc.sleep = sleep
            raise


class TestBackoffDelay(unittest.TestCase):
    def test_whole_seconds_stay_exact(self):
        self.assertEqual(plume._backoff_delay(0, retry_after="2"), 2.0)
        self.assertEqual(plume._backoff_delay(0, retry_after="999"), 999.0)
        self.assertEqual(plume._backoff_delay(3, retry_after=" 7 "), 7.0)

    def test_decimal_seconds(self):
        for _ in range(50):
            delay = plume._backoff_delay(0, retry_after="1.5")
            self.assertGreaterEqual(delay, 1.5)
            self.assertLessEqual(delay, 1.5 + plume.RETRY_AFTER_JITTER_S)

    def test_milliseconds(self):
        for _ in range(50):
            delay = plume._backoff_delay(0, retry_after_ms="2500")
            self.assertGreaterEqual(delay, 2.5)
            self.assertLessEqual(delay, 2.5 + plume.RETRY_AFTER_JITTER_S)

    def test_milliseconds_beat_retry_after(self):
        delay = plume._backoff_delay(0, retry_after="30", retry_after_ms="1000")
        self.assertLess(delay, 2.0)

    def test_bad_milliseconds_fall_back_to_retry_after(self):
        for junk in ("abc", "-5", "1e3", "1.5", "", "12345678901", None, 7):
            self.assertEqual(
                plume._backoff_delay(0, retry_after="4", retry_after_ms=junk), 4.0)

    def test_bad_decimals_are_not_taken_as_seconds(self):
        for junk in ("-1.5", "1e3", "1.5555", ".5", "1.", "nan", "inf"):
            delay = plume._backoff_delay(0, retry_after=junk)
            self.assertLessEqual(delay, plume.HTTP_BACKOFF_BASE, junk)

    def test_future_http_date_gets_jitter_and_past_stays_zero(self):
        future = email.utils.formatdate(timeval=time.time() + 60, usegmt=True)
        with mock.patch.object(plume.secrets, "SystemRandom") as rng:
            rng.return_value.uniform.return_value = 1000.0  # unmistakable
            delay = plume._backoff_delay(0, retry_after=future)
        rng.return_value.uniform.assert_called_once_with(
            0.0, plume.RETRY_AFTER_JITTER_S)
        # The header holds whole seconds; the margin allows for a slow machine.
        self.assertGreater(delay, 1050.0)
        self.assertLessEqual(delay, 1060.0)
        past = email.utils.formatdate(timeval=0, usegmt=True)
        self.assertEqual(plume._backoff_delay(0, retry_after=past), 0.0)

    def test_exponential_path_unchanged(self):
        for attempt in range(8):
            delay = plume._backoff_delay(attempt)
            ceiling = min(plume.HTTP_BACKOFF_CAP, plume.HTTP_BACKOFF_BASE * 2 ** attempt)
            self.assertLessEqual(delay, ceiling)
            self.assertGreaterEqual(delay, ceiling * 0.75)

    def test_jitter_is_small(self):
        self.assertLessEqual(plume.RETRY_AFTER_JITTER_S, 0.15)


class TestTransientErrors(unittest.TestCase):
    def test_listed(self):
        for kind in (http.client.BadStatusLine, http.client.ResponseNotReady,
                     http.client.IncompleteRead, TimeoutError, OSError):
            self.assertIn(kind, plume._TRANSIENT_RESPONSE_ERRORS)

    def test_bad_status_line_is_retried(self):
        data, sleep = post([http.client.BadStatusLine("''"), Resp()])
        self.assertEqual(data, {"ok": True})
        self.assertEqual(sleep.call_count, 1)

    def test_response_not_ready_is_retried(self):
        data, _sleep = post([http.client.ResponseNotReady(), Resp()])
        self.assertEqual(data, {"ok": True})

    def test_exhausted_drop_is_a_friendly_transient_error(self):
        with self.assertRaises(plume.BackendError) as ctx:
            post([http.client.BadStatusLine("x")] * 4)
        self.assertIn("did not respond in time", str(ctx.exception))
        self.assertTrue(ctx.exception.transient)

    def test_non_transient_errors_are_not_marked(self):
        for code in (401, 403, 404, 400):
            with self.assertRaises(plume.BackendError) as ctx:
                post([http_error(code)])
            self.assertFalse(getattr(ctx.exception, "transient", False), code)

    def test_exhausted_503_and_529_are_marked(self):
        for code in (503, 529, 429, 500):
            with self.assertRaises(plume.BackendError) as ctx:
                post([http_error(code)] * 4, retryable_codes=plume.HTTP_RETRYABLE_CODES | {529})
            self.assertTrue(ctx.exception.transient, code)

    def test_unreachable_network_is_marked(self):
        with self.assertRaises(plume.BackendError) as ctx:
            post([urllib.error.URLError(OSError("down"))] * 4)
        self.assertTrue(ctx.exception.transient)

    def test_a_refused_connection_that_fails_fast_is_not_marked(self):
        with self.assertRaises(plume.BackendError) as ctx:
            post([urllib.error.URLError(ConnectionRefusedError())],
                 fail_fast_connection_refused=True)
        self.assertFalse(getattr(ctx.exception, "transient", False))

    def test_a_long_retry_after_is_marked_transient(self):
        with self.assertRaises(plume.BackendError) as ctx:
            post([http_error(429, Retry_After="999")], max_retry_wait=30.0)
        self.assertIn("longer pause", str(ctx.exception))
        self.assertTrue(ctx.exception.transient)


class TestRetryAfterHeaders(unittest.TestCase):
    def test_retry_after_ms_is_used(self):
        _data, sleep = post([http_error(429, retry_after_ms="1500"), Resp()])
        waited = sleep.call_args[0][0]
        self.assertGreaterEqual(waited, 1.5)
        self.assertLessEqual(waited, 1.5 + plume.RETRY_AFTER_JITTER_S)

    def test_decimal_retry_after_is_used(self):
        _data, sleep = post([http_error(503, Retry_After="2.5"), Resp()])
        waited = sleep.call_args[0][0]
        self.assertGreaterEqual(waited, 2.5)
        self.assertLessEqual(waited, 2.65)

    def test_whole_retry_after_is_exact(self):
        _data, sleep = post([http_error(503, Retry_After="3"), Resp()])
        self.assertEqual(sleep.call_args[0][0], 3.0)

    def test_retry_status_shows_the_wait(self):
        seen = []
        post([http_error(429, retry_after_ms="2000"), Resp()],
             on_retry_detail=lambda n, m, reason, wait: seen.append((n, m, reason, wait)))
        self.assertEqual(seen[0][:3], (2, 4, "http_429"))
        self.assertAlmostEqual(seen[0][3], 2.0, delta=0.2)

    def test_milliseconds_over_budget_are_refused(self):
        with self.assertRaises(plume.BackendError):
            post([http_error(429, retry_after_ms="60000")], max_retry_wait=30.0)

    def test_waiter_without_ms_calls_backoff_as_before(self):
        wait = plume._make_retry_waiter("X", 4, 30.0)
        with mock.patch.object(plume, "_backoff_delay", return_value=0.0) as delay, \
                mock.patch.object(plume.time, "sleep"):
            wait(0, "2", "http_5xx")
        delay.assert_called_once_with(0, "2")


class TestCircuitBreaker(unittest.TestCase):
    def make(self, **kw):
        self.now = [100.0]
        return plume.BackendCircuitBreaker(clock=lambda: self.now[0], **kw)

    def test_defaults_match_the_plan(self):
        self.assertEqual((plume.CIRCUIT_FAILURE_THRESHOLD,
                          plume.CIRCUIT_BASE_COOLDOWN_S,
                          plume.CIRCUIT_MAX_COOLDOWN_S), (3, 30.0, 120.0))

    def test_closed_until_the_threshold(self):
        cb = self.make()
        self.assertEqual(cb.record_transient_failure("anthropic"), 0.0)
        self.assertEqual(cb.record_transient_failure("anthropic"), 0.0)
        self.assertEqual(cb.remaining_cooldown("anthropic"), 0.0)

    def test_third_failure_opens_a_30_second_cooldown(self):
        cb = self.make()
        for _ in range(2):
            cb.record_transient_failure("anthropic")
        self.assertEqual(cb.record_transient_failure("anthropic"), 30.0)
        self.assertEqual(cb.remaining_cooldown("anthropic"), 30.0)

    def test_cooldown_counts_down_and_ends(self):
        cb = self.make()
        for _ in range(3):
            cb.record_transient_failure("anthropic")
        self.now[0] += 10
        self.assertEqual(cb.remaining_cooldown("anthropic"), 20.0)
        self.now[0] += 25
        self.assertEqual(cb.remaining_cooldown("anthropic"), 0.0)

    def test_repeated_failures_double_up_to_the_cap(self):
        cb = self.make()
        waits = [cb.record_transient_failure("anthropic") for _ in range(7)]
        self.assertEqual(waits, [0.0, 0.0, 30.0, 60.0, 120.0, 120.0, 120.0])

    def test_success_clears_at_once(self):
        cb = self.make()
        for _ in range(3):
            cb.record_transient_failure("anthropic")
        cb.record_success("anthropic")
        self.assertEqual(cb.remaining_cooldown("anthropic"), 0.0)
        self.assertEqual(cb.record_transient_failure("anthropic"), 0.0)  # counting restarted

    def test_backends_are_independent(self):
        cb = self.make()
        for _ in range(3):
            cb.record_transient_failure("anthropic")
        self.assertEqual(cb.remaining_cooldown("ollama"), 0.0)
        cb.record_success("ollama")
        self.assertGreater(cb.remaining_cooldown("anthropic"), 0.0)

    def test_unknown_backend_and_reset(self):
        cb = self.make()
        self.assertEqual(cb.remaining_cooldown("nothing"), 0.0)
        for _ in range(3):
            cb.record_transient_failure("anthropic")
        cb.reset()
        self.assertEqual(cb.remaining_cooldown("anthropic"), 0.0)

    def test_custom_settings_and_a_floor_of_one(self):
        cb = self.make(threshold=0, base_cooldown=5, max_cooldown=7)
        self.assertEqual(cb.record_transient_failure("a"), 5.0)
        self.assertEqual(cb.record_transient_failure("a"), 7.0)

    def test_threadsafe_counting(self):
        cb = plume.BackendCircuitBreaker(threshold=10 ** 9)
        threads = [threading.Thread(
            target=lambda: [cb.record_transient_failure("a") for _ in range(500)])
            for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(cb._state["a"]["failures"], 4000)

    def test_a_module_level_breaker_exists(self):
        self.assertIsInstance(plume.BACKEND_CIRCUIT, plume.BackendCircuitBreaker)

    def test_status_text(self):
        self.assertEqual(plume.format_circuit_status(25.2),
                         "Watch paused: Claude is not responding. Trying again in 26 s")
        for junk in (None, "x", -3, 0):
            self.assertTrue(plume.format_circuit_status(junk).endswith("in 1 s"))


class TestCircuitWiring(unittest.TestCase):
    def setUp(self):
        self.cb = plume.BackendCircuitBreaker()
        patcher = mock.patch.object(plume, "BACKEND_CIRCUIT", self.cb)
        patcher.start()
        self.addCleanup(patcher.stop)

    def failures(self, key="anthropic"):
        return self.cb._state.get(key, {}).get("failures", 0)

    def test_an_exhausted_outage_counts_one_failure(self):
        with self.assertRaises(plume.BackendError):
            post([http_error(503)] * 4, circuit_key="anthropic")
        self.assertEqual(self.failures(), 1)

    def test_three_failed_requests_open_the_circuit(self):
        for _ in range(3):
            with self.assertRaises(plume.BackendError):
                post([http_error(503)] * 4, circuit_key="anthropic")
        self.assertGreater(self.cb.remaining_cooldown("anthropic"), 0.0)

    def test_success_resets(self):
        for _ in range(2):
            with self.assertRaises(plume.BackendError):
                post([http_error(503)] * 4, circuit_key="anthropic")
        post([Resp()], circuit_key="anthropic")
        self.assertEqual(self.failures(), 0)

    def test_a_success_after_retries_is_a_success(self):
        post([http_error(503), http_error(503), Resp()], circuit_key="anthropic")
        self.assertEqual(self.failures(), 0)

    def test_client_errors_and_cancels_do_not_count(self):
        for code in (400, 401, 403, 404):
            with self.assertRaises(plume.BackendError):
                post([http_error(code)], circuit_key="anthropic")
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(plume.BackendError):
            post([Resp()], circuit_key="anthropic", cancel_event=cancel)
        self.assertEqual(self.failures(), 0)

    def test_without_a_key_nothing_is_recorded(self):
        with self.assertRaises(plume.BackendError):
            post([http_error(503)] * 4)
        post([Resp()])
        self.assertEqual(self.cb._state, {})

    def test_keys_are_per_backend(self):
        with self.assertRaises(plume.BackendError):
            post([urllib.error.URLError(OSError("down"))] * 4, circuit_key="ollama")
        self.assertEqual(self.failures("ollama"), 1)
        self.assertEqual(self.failures("anthropic"), 0)

    def test_an_open_circuit_never_blocks_a_request(self):
        for _ in range(3):
            self.cb.record_transient_failure("anthropic")
        data, _sleep = post([Resp()], circuit_key="anthropic")
        self.assertEqual(data, {"ok": True})
        self.assertEqual(self.cb.remaining_cooldown("anthropic"), 0.0)

    def test_call_anthropic_and_call_ollama_pass_their_keys(self):
        cfg = dict(plume.DEFAULT_CONFIG, anthropic_api_key="sk-test")
        reply = {"content": [{"type": "text", "text": "x"}], "message": {"content": "y"}}
        with mock.patch.object(plume, "_http_post_json", return_value=reply) as call:
            plume.call_anthropic(cfg, "s", "u")
            self.assertEqual(call.call_args[1]["circuit_key"], "anthropic")
            plume.call_ollama(cfg, "s", "u")
            self.assertEqual(call.call_args[1]["circuit_key"], "ollama")

    def test_run_backend_fallback_still_works(self):
        cfg = dict(plume.DEFAULT_CONFIG, anthropic_api_key="sk-test",
                   fallback_to_ollama=True, ollama_model="m")
        calls = []

        def fake(url, *a, **k):
            calls.append(k.get("circuit_key"))
            if k.get("circuit_key") == "anthropic":
                raise plume._transient(plume.BackendError("down"))
            return {"message": {"content": "{}"}}

        with mock.patch.object(plume, "_http_post_json", side_effect=fake):
            try:
                plume.run_backend(cfg, "s", "u")
            except plume.BackendError:
                pass
        self.assertEqual(calls[:1], ["anthropic"])


class TestOllamaList(unittest.TestCase):
    def run_list(self, sequence):
        items = iter(sequence)

        def fake(*_a, **_k):
            item = next(items)
            if isinstance(item, BaseException):
                raise item
            return item

        with mock.patch.object(plume.urllib.request, "urlopen", side_effect=fake) as urlopen, \
                mock.patch.object(plume.time, "sleep") as sleep:
            try:
                return plume.list_ollama_models(), urlopen.call_count, sleep.call_count
            except plume.BackendError as exc:
                exc.calls, exc.sleeps = urlopen.call_count, sleep.call_count
                raise

    GOOD = Resp(b'{"models": [{"name": "m1"}, {"name": "m2"}, {"x": 1}]}')

    def test_reads_names(self):
        names, calls, _s = self.run_list([self.GOOD])
        self.assertEqual((names, calls), (["m1", "m2"], 1))

    def test_the_read_is_capped(self):
        class Spy(Resp):
            sizes = []

            def read(self, size=-1):
                Spy.sizes.append(size)
                return super().read(size)

        self.run_list([Spy(b'{"models": []}')])
        self.assertEqual(Spy.sizes, [plume.HTTP_MAX_TAGS_BYTES + 1])

    def test_an_oversize_list_is_refused_without_retry(self):
        big = Resp(b'{"models": [' + b'{"name": "m"},' * 60000 + b'{"name": "m"}]}')
        self.assertGreater(len(big.body), plume.HTTP_MAX_TAGS_BYTES)
        with self.assertRaises(plume.BackendError) as ctx:
            self.run_list([big])
        self.assertIn("too large", str(ctx.exception))
        self.assertEqual(ctx.exception.calls, 1)

    def test_503_then_ok(self):
        names, calls, sleeps = self.run_list([http_error(503), self.GOOD])
        self.assertEqual((names, calls, sleeps), (["m1", "m2"], 2, 1))

    def test_timeout_then_ok(self):
        names, calls, _s = self.run_list([TimeoutError(), self.GOOD])
        self.assertEqual((names, calls), (["m1", "m2"], 2))

    def test_dropped_connection_then_ok(self):
        for failure in (http.client.BadStatusLine("x"), http.client.ResponseNotReady(),
                        urllib.error.URLError(TimeoutError())):
            names, calls, _s = self.run_list([failure, self.GOOD])
            self.assertEqual((names, calls), (["m1", "m2"], 2))

    def test_gives_up_after_two_attempts(self):
        with self.assertRaises(plume.BackendError) as ctx:
            self.run_list([http_error(503), http_error(503), self.GOOD])
        self.assertEqual(ctx.exception.calls, 2)
        self.assertIn("temporary error", str(ctx.exception))

    def test_not_running_is_reported_at_once(self):
        with self.assertRaises(plume.BackendError) as ctx:
            self.run_list([urllib.error.URLError(ConnectionRefusedError()), self.GOOD])
        self.assertEqual((ctx.exception.calls, ctx.exception.sleeps), (1, 0))
        self.assertIn("Is it running?", str(ctx.exception))

    def test_other_http_errors_are_not_retried(self):
        for code in (400, 401, 404):
            with self.assertRaises(plume.BackendError) as ctx:
                self.run_list([http_error(code), self.GOOD])
            self.assertEqual(ctx.exception.calls, 1, code)

    def test_unreadable_lists_are_not_retried(self):
        for body in (b"[]", b"not json", b'{"models": NaN}', b"\xff\xfe"):
            with self.assertRaises(plume.BackendError) as ctx:
                self.run_list([Resp(body), self.GOOD])
            self.assertEqual(ctx.exception.calls, 1, body)
            self.assertIn("could not be read", str(ctx.exception))

    def test_attempt_count_constant(self):
        self.assertEqual(plume.OLLAMA_LIST_ATTEMPTS, 2)
        self.assertEqual(plume.HTTP_MAX_TAGS_BYTES, 512 * 1024)


class _Var:
    pass


@GUI
class TestWatchWiring(unittest.TestCase):
    def setUp(self):
        self.cb = plume.BackendCircuitBreaker()
        patcher = mock.patch.object(plume, "BACKEND_CIRCUIT", self.cb)
        patcher.start()
        self.addCleanup(patcher.stop)

    def app(self):
        app = types.SimpleNamespace(
            _watch_after_id="x", _watch_active=True, _watch_id=3, _watch_busy=False,
            _watch_fuse_blown=mock.Mock(return_value=False),
            _refresh_status=mock.Mock(), _schedule_watch_tick=mock.Mock(),
            _capture_area=mock.Mock(return_value=None), _stop_watch=mock.Mock(),
            _schedule_status=mock.Mock(), _show_quick_reply_banner=mock.Mock(),
            _watch_state_text=lambda: "watching",
        )
        for name in ("_watch_tick", "_schedule_watch_retry", "_watch_reply_delivered"):
            setattr(app, name, types.MethodType(getattr(plume.PlumeApp, name), app))
        return app

    def open_circuit(self):
        for _ in range(3):
            self.cb.record_transient_failure("anthropic")

    def test_a_cooling_tick_waits_quietly(self):
        app = self.app()
        self.open_circuit()
        app._watch_tick(3)
        app._capture_area.assert_not_called()
        app._schedule_watch_tick.assert_called_once_with(3)
        text = app._refresh_status.call_args[1]["state"]
        self.assertTrue(text.startswith("Watch paused: Claude is not responding."))
        app._show_quick_reply_banner.assert_not_called()
        self.assertTrue(app._watch_cooling)

    def test_the_tick_resumes_and_restores_the_status(self):
        app = self.app()
        self.open_circuit()
        app._watch_tick(3)
        self.cb.record_success("anthropic")
        app._watch_tick(3)
        app._capture_area.assert_called_once()
        self.assertEqual(app._refresh_status.call_args[1]["state"], "watching")
        self.assertFalse(app._watch_cooling)

    def test_no_status_churn_when_the_circuit_never_opened(self):
        app = self.app()
        app._watch_tick(3)
        app._refresh_status.assert_not_called()

    def test_a_cooldown_only_gates_claude(self):
        app = self.app()
        self.cb.record_transient_failure("ollama")
        self.cb.record_transient_failure("ollama")
        self.cb.record_transient_failure("ollama")
        app._watch_tick(3)
        app._capture_area.assert_called_once()  # Watch uses Claude only

    def test_manual_paths_never_look_at_the_circuit(self):
        for name in ("_translate", "_compose_submit", "_correct_then_translate",
                     "_capture_chat"):
            body = SRC.split("def {}(".format(name), 1)[1].split("\n        def ", 1)[0]
            self.assertNotIn("remaining_cooldown", body, name)
        watch = SRC.split("def _watch_tick(", 1)[1].split("\n        def ", 1)[0]
        self.assertIn('BACKEND_CIRCUIT.remaining_cooldown("anthropic")', watch)

    def test_retry_progress_reaches_the_status_bar(self):
        app = self.app()
        app._schedule_watch_retry(3, 2, 4, "http_429", 1.2)
        text = app._schedule_status.call_args[0][0]
        self.assertTrue(text.startswith("Retrying Claude API (2 of 4): HTTP 429"))

    def test_a_stale_watch_retry_is_ignored(self):
        app = self.app()
        app._schedule_watch_retry(2, 2, 4, "http_429", 1)
        app._watch_active = False
        app._schedule_watch_retry(3, 2, 4, "http_429", 1)
        app._schedule_status.assert_not_called()

    def test_the_reply_snapshot_carries_the_retry_callback(self):
        body = SRC.split("def _watch_tick_delivered(", 1)[1].split("\n        def ", 1)[0]
        self.assertIn('snapshot["_on_retry_detail"]', body)
        self.assertIn("_schedule_watch_retry", body)

    def test_a_failed_reply_restores_the_watch_status(self):
        app = self.app()
        app._watch_replies = 0
        app._watch_reply_delivered(3, "Salut", ("error", "Claude is down."))
        app._show_quick_reply_banner.assert_called_once()
        self.assertEqual(app._refresh_status.call_args[1]["state"], "watching")
        app._schedule_watch_tick.assert_called_once_with(3)


@GUI
class TestComposeRetry(unittest.TestCase):
    def app(self, bar):
        app = types.SimpleNamespace(_compose_bar=bar, _compose_id=5)
        app._compose_retry = types.MethodType(plume.PlumeApp._compose_retry, app)
        return app

    def test_retry_text_reaches_the_bar(self):
        bar = mock.Mock()
        self.app(bar)._compose_retry(5, 2, 4, "http_429", 2.4)
        status_for, wait = bar.show_retry.call_args[0]
        self.assertEqual(wait, 2.4)
        self.assertEqual(
            status_for(2),
            "Retrying Claude API (2 of 4): HTTP 429 (rate limited), waiting 2 s…"
            "  (Esc cancels)")

    def test_a_cancelled_or_superseded_request_is_ignored(self):
        bar = mock.Mock()
        self.app(bar)._compose_retry(4, 2, 4, "http_429", 2)
        self.app(None)._compose_retry(5, 2, 4, "http_429", 2)
        bar.show_retry.assert_not_called()

    def test_submit_attaches_the_callback_that_posts_to_the_tk_thread(self):
        bar = mock.Mock()
        bar.tone = "Brief"
        posted = []
        app = types.SimpleNamespace(
            config_data=dict(plume.DEFAULT_CONFIG, anthropic_api_key="sk-test",
                             privacy_ack=True),
            _compose_bar=bar, _compose_id=0, _compose_cancel=threading.Event(),
            _compose_context=None, _current_tones=lambda: [],
            _current_writing_profile=lambda: {},
            _thread_context=lambda _m: [], _capture_post=posted.append,
            _compose_retry=mock.Mock(), _compose_delivered=mock.Mock(),
        )
        app._compose_submit = types.MethodType(plume.PlumeApp._compose_submit, app)
        seen = {}

        def fake(snapshot, *_a, **_k):
            seen["callback"] = snapshot["_on_retry_detail"]
            return plume.parse_quick_compose_result('{"french": "Oui", "english": "Yes"}')

        with mock.patch.object(plume, "quick_compose", side_effect=fake):
            app._compose_submit("Yes")
            for thread in threading.enumerate():
                if thread is not threading.current_thread() and thread.daemon:
                    thread.join(2)
        seen["callback"](2, 4, "http_5xx", 3)
        posted[-1]()  # the Tk-thread hop (the delivery hop came first)
        app._compose_retry.assert_called_once_with(1, 2, 4, "http_5xx", 3)


@GUI
class TestBarCountdown(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import tkinter as tk
            cls.root = tk.Tk()
            cls.root.withdraw()
        except Exception as exc:  # pragma: no cover - no display
            raise unittest.SkipTest("no Tk display: {}".format(exc))

    @classmethod
    def tearDownClass(cls):
        try:
            cls.root.destroy()
        except Exception:  # pragma: no cover
            pass

    def bar(self):
        with mock.patch.object(plume, "set_foreground_window"):
            bar = plume.QuickComposeBar(self.root)
        self.addCleanup(bar.close)
        bar.set_busy("Translating…")
        self.scheduled = []
        bar.after = lambda ms, fn, *a: self.scheduled.append((ms, fn, a)) or "id{}".format(
            len(self.scheduled))
        bar.after_cancel = mock.Mock()
        return bar

    def run_pending(self):
        ms, fn, args = self.scheduled.pop(0)
        self.assertEqual(ms, 1000)
        fn(*args)

    def test_counts_down_then_restores_the_busy_text(self):
        bar = self.bar()
        bar.show_retry(lambda n: "wait {}".format(n), 2)
        self.assertEqual(bar.status.cget("text"), "wait 2")
        self.run_pending()
        self.assertEqual(bar.status.cget("text"), "wait 1")
        self.run_pending()
        self.assertEqual(bar.status.cget("text"), "Translating…")
        self.assertEqual(self.scheduled, [])

    def test_a_newer_retry_replaces_the_countdown(self):
        bar = self.bar()
        bar.show_retry(lambda n: "first {}".format(n), 5)
        bar.show_retry(lambda n: "second {}".format(n), 3)
        bar.after_cancel.assert_called_once_with("id1")
        self.assertEqual(bar.status.cget("text"), "second 3")

    def test_junk_seconds_do_not_crash(self):
        bar = self.bar()
        for junk in (None, "x", -4, float("inf")):
            bar.show_retry(lambda n: "wait {}".format(n), junk)
        self.assertEqual(bar.status.cget("text"), "Translating…")

    def test_closing_cancels_and_a_late_tick_is_harmless(self):
        bar = self.bar()
        bar.show_retry(lambda n: "wait {}".format(n), 5)
        pending = list(self.scheduled)
        bar.close()
        bar.after_cancel.assert_called_with("id1")
        for _ms, fn, args in pending:
            fn(*args)  # must not raise on a destroyed bar

    def test_no_retry_after_close(self):
        bar = self.bar()
        bar.close()
        bar.show_retry(lambda n: "wait", 3)
        self.assertEqual(self.scheduled, [])


class TestVersion(unittest.TestCase):
    def test_app_version(self):
        self.assertEqual(plume.APP_VERSION, "2.10")


if __name__ == "__main__":
    unittest.main()
