#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Regression test suite for macOS threading and event loop pumping (Issue #61).
Verifies:
1. _wait_for_future completes immediately for resolved futures.
2. _wait_for_future re-raises exceptions from futures.
3. _wait_for_future raises TimeoutError on timeout expiry.
4. _wait_for_future invokes _pump_macos_main_loop when on macOS main thread.
5. _wait_for_future bypasses pumping when called from background threads.
6. Real MPV playback and property waiting works seamlessly in headless mode.
"""

import os
import sys
import time
import threading
import unittest
from unittest import mock
from concurrent.futures import Future, TimeoutError

# Ensure repo directory is in path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
import mpv

TESTVID = os.path.join(os.path.dirname(__file__), 'test.webm')


class TestMacOSThreadingWait(unittest.TestCase):
    def setUp(self):
        self.player = mpv.MPV(vo='null')

    def tearDown(self):
        if self.player:
            self.player.terminate()
            self.player = None

    def test_future_already_done(self):
        f = Future()
        f.set_result(42)
        res = self.player._wait_for_future(f, timeout=1.0)
        self.assertEqual(res, 42)

    def test_future_exception(self):
        f = Future()
        f.set_exception(ValueError("test error"))
        with self.assertRaises(ValueError):
            self.player._wait_for_future(f, timeout=1.0)

    def test_future_timeout(self):
        f = Future()
        start = time.time()
        with self.assertRaises(TimeoutError):
            self.player._wait_for_future(f, timeout=0.1)
        elapsed = time.time() - start
        self.assertAlmostEqual(elapsed, 0.1, delta=0.08)

    def test_macos_pump_loop_invoked_on_main_thread(self):
        pumps = []

        def mock_pump(timeout=0.02):
            pumps.append(timeout)

        f = Future()

        def resolve_later():
            time.sleep(0.06)
            f.set_result('mac_ok')

        t = threading.Thread(target=resolve_later)
        t.start()

        with mock.patch('sys.platform', 'darwin'):
            with mock.patch('mpv._pump_macos_main_loop', side_effect=mock_pump):
                res = self.player._wait_for_future(f, timeout=1.0)

        t.join()
        self.assertEqual(res, 'mac_ok')
        self.assertGreater(len(pumps), 0, "Expected _pump_macos_main_loop to be called on macOS main thread")

    def test_macos_pump_loop_bypassed_on_background_thread(self):
        pumps = []

        def mock_pump(timeout=0.02):
            pumps.append(timeout)

        f = Future()
        res_container = []

        def worker():
            with mock.patch('sys.platform', 'darwin'):
                with mock.patch('mpv._pump_macos_main_loop', side_effect=mock_pump):
                    res = self.player._wait_for_future(f, timeout=1.0)
                    res_container.append(res)

        t = threading.Thread(target=worker)
        t.start()
        time.sleep(0.03)
        f.set_result('bg_ok')
        t.join()

        self.assertEqual(res_container, ['bg_ok'])
        self.assertEqual(len(pumps), 0, "Secondary threads must not pump main run loop")

    def test_real_playback_wait(self):
        if not os.path.exists(TESTVID):
            self.skipTest(f"Test video {TESTVID} not found")
        self.player.play(TESTVID)
        # Should complete playing test.webm (short clip) within timeout
        self.player.wait_for_playback(timeout=5.0)

    def test_real_property_wait(self):
        if not os.path.exists(TESTVID):
            self.skipTest(f"Test video {TESTVID} not found")
        self.player.play(TESTVID)
        # Wait until playback is active (not idle)
        self.player.wait_until_playing(timeout=5.0)
        self.assertFalse(self.player.idle_active)


if __name__ == '__main__':
    unittest.main()
