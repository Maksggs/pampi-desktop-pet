import unittest

from pampi.gestures import Carry, Gesture, Press


class GestureTests(unittest.TestCase):
    def test_distance_and_time_boundaries(self):
        self.assertIs(Press(0, 0, 0).release(7, 0, 299), Gesture.CLICK)
        self.assertIs(Press(0, 0, 0).release(8, 0, 299), Gesture.CLICK)
        self.assertIs(Press(0, 0, 0).release(9, 0, 299), Gesture.DRAG)
        self.assertIs(Press(0, 0, 0).release(9, 0, 300), Gesture.HOLD)
        self.assertIs(Press(0, 0, 0).release(0, 0, 301), Gesture.HOLD)

    def test_choice_is_latched(self):
        press = Press(3, 4, 0)
        self.assertIs(press.track(12, 4, 20), Gesture.DRAG)
        self.assertIs(press.release(3, 4, 800), Gesture.DRAG)
        press = Press(3, 4, 0)
        self.assertIs(press.track(3, 4, 300), Gesture.HOLD)
        self.assertIs(press.release(100, 4, 500), Gesture.HOLD)

    def test_offset_edges_and_one_landing(self):
        carry = Carry.from_press(Press(110, 125, 0), 130, 162, 64, 446, 125)
        carry.follow(160, 90)
        self.assertEqual(carry.pose(100), (180, 127, "перенос"))
        carry.follow(1000, -1000)
        self.assertEqual(carry.pose(110), (446, 125, "перенос"))
        carry.drop(110)
        carry.drop(300)
        carry.follow(100, 0)
        self.assertEqual(carry.pose(290), (446, 162, "посадка"))
        self.assertEqual(carry.pose(560), (446, 162, None))
