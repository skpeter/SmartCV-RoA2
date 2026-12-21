from __future__ import annotations

from game_harness import CommonTests, GameTestCase, frame

CHARACTER_SELECT = frame([((863, 42), (234, 209, 255)), ((807, 20), (250, 250, 255))])
STAGE_SELECT = frame([((75, 540), (252, 250, 255))])
VERSUS = frame([((1075, 69), (252, 250, 255)), ((855, 985), (252, 250, 255))])
STOCK_TAKEN = frame(
    [((385, 390), (250, 250, 250)), ((1469, 390), (250, 250, 250))], background=(90, 90, 90))


class RoA2Tests(CommonTests, GameTestCase):
    game = "roa2"

    def _start_match(self):
        self.poll(CHARACTER_SELECT)
        self.assertEqual(self.payload["state"], "character_select")
        characters = self.names.characters[:2]
        self.read_text.side_effect = [["Tag One", "Tag Two"], characters]
        self.poll(STAGE_SELECT)
        self.assertEqual(self.payload["state"], "stage_select")
        self.assertEqual([p["character"] for p in self.players], characters)
        self.assertEqual([p["name"] for p in self.players], ["Tag One", "Tag Two"])
        self.read_text.side_effect = [[self.names.stages[0]]]
        self.poll(VERSUS)
        self.assertEqual(self.payload["state"], "in_game")
        self.assertEqual(self.payload["stage"], self.names.stages[0])

    def test_match_from_character_select_to_game_end(self):
        self._start_match()
        self.read_text.side_effect = [["32"]]
        self.poll(STOCK_TAKEN)
        self.assertEqual([p["stocks"] for p in self.players], [3, 2])
        self.read_text.side_effect = [["2"], ["45%"], ["0"], ["12O%"]]
        self.poll(frame())
        self.assertEqual(self.payload["state"], "game_end")
        self.assertEqual(self.players[1]["stocks"], 0)
        self.assertEqual([p["damage"] for p in self.players], [45, 120])

    def test_unreadable_game_end_keeps_the_match_open(self):
        self._start_match()
        self.read_text.side_effect = None
        self.poll(frame())
        self.assertEqual(self.payload["state"], "in_game")

    def test_failed_ocr_stops_after_the_retry_limit(self):
        self.payload["state"] = "stage_select"
        self.poll(frame(), times=20)
        self.assertEqual(self.read_text.call_count, 2 * self.routines.CHAR_OCR_MAX_TRIES)
