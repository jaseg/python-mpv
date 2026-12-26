import ctypes
import unittest
from unittest import mock

import mpv


class TestPropertyAssignment(unittest.TestCase):
    """Exercise Python attribute dispatch without starting a media player."""

    def setUp(self):
        self.player = mpv.MPV.__new__(mpv.MPV)
        self.player.handle = None
        self.player._core_shutdown = False

    def unavailable_property(self):
        return mpv.ErrorCode.exception_for_ec(mpv.ErrorCode.PROPERTY_UNAVAILABLE)

    def test_unavailable_property_does_not_shadow_backend_value(self):
        with mock.patch.object(mpv, '_mpv_set_property_string', side_effect=self.unavailable_property()):
            try:
                self.player.time_pos = 1.23
            except mpv.PropertyUnavailableError:
                pass

        def get_time_pos(handle, name, fmt, out):
            self.assertEqual(name, b'time-pos')
            node = ctypes.cast(out, ctypes.POINTER(mpv.MpvNode)).contents
            node.format = mpv.MpvFormat.DOUBLE
            node.val.double = 2.34

        with mock.patch.object(mpv, '_mpv_get_property', side_effect=get_time_pos):
            with mock.patch.object(mpv, '_mpv_free_node_contents'):
                self.assertEqual(self.player.time_pos, 2.34)

    def test_unavailable_property_reports_error(self):
        with mock.patch.object(mpv, '_mpv_set_property_string', side_effect=self.unavailable_property()):
            with self.assertRaises(mpv.PropertyUnavailableError):
                self.player.time_pos = 1.23
        self.assertNotIn('time_pos', vars(self.player))

    def test_unknown_property_can_still_be_a_python_attribute(self):
        error = mpv.ErrorCode.exception_for_ec(mpv.ErrorCode.PROPERTY_NOT_FOUND)
        with mock.patch.object(mpv, '_mpv_set_property_string', side_effect=error):
            self.player.local_value = 'local'
        self.assertEqual(self.player.local_value, 'local')

    def test_available_property_assignment_reaches_backend(self):
        with mock.patch.object(mpv, '_mpv_set_property_string') as setter:
            self.player.time_pos = 1.23
        setter.assert_called_once_with(self.player.handle, b'time-pos', b'1.23')
        self.assertNotIn('time_pos', vars(self.player))
