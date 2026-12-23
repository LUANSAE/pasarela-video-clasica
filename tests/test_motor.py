from pathlib import Path
import tempfile
import unittest

from motor_video import Cue, build_scenes, read_timing, subtitles
from original import format_srt_time


class MotorTests(unittest.TestCase):
    def test_srt_utf8_and_fractional_time(self):
        cues = subtitles("\ufeff1\r\n00:00:01,120 --> 00:00:02,340\r\nHola, canción.\r\n")
        self.assertEqual(cues, [Cue(1.12, 2.34, "Hola, canción.")])
        self.assertEqual(format_srt_time(59.9998), "00:01:00,000")

    def test_numbered_images_use_instrumentals_in_order(self):
        pictures = [Path(name) for name in [
            "00.png", "01 - Primera frase.png", "01.5.png", "02 - Segunda frase.png", "03.png",
        ]]
        cues = [Cue(1, 2, "Primera frase"), Cue(3, 4, "Segunda frase")]
        scenes = build_scenes(pictures, cues, 5)
        self.assertEqual([scene.image_path for scene in scenes], pictures)
        self.assertEqual([scene.start for scene in scenes], [0, 1, 2, 3, 4])
        self.assertEqual(scenes[-1].end, 5)

    def test_manual_csv_produces_timeline_and_subtitles(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "tiempos.csv"
            source.write_text("imagen;inicio;fin;texto\n00.png;0;2;Comienzo\n03.png;2;5;Cierre\n",
                              encoding="utf-8")
            cues, times = read_timing(source)
        self.assertEqual([cue.text for cue in cues], ["Comienzo", "Cierre"])
        scenes = build_scenes([Path("00.png"), Path("03.png")], cues, 5, manual=times)
        self.assertEqual([scene.image_name for scene in scenes], ["00.png", "03.png"])


if __name__ == "__main__":
    unittest.main()
