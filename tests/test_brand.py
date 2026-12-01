import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = Path(os.environ.get("LAGOON_UPSTREAM", "/home/claude/src/Krabs-Lagoon"))
sys.path.insert(0, str(ROOT))
import brand_calgary  # noqa: E402
import brand_canada  # noqa: E402
import brand_yyc  # noqa: E402


class BrandTests(unittest.TestCase):
    def test_three_passes_apply_to_pinned_upstream(self):
        with tempfile.TemporaryDirectory() as tmp:
            public = Path(tmp) / "public"
            shutil.copytree(UPSTREAM / "public", public)
            for mod in (brand_yyc, brand_canada, brand_calgary):
                mod.main(str(public / "index.html"))
            html = (public / "index.html").read_text(encoding="utf-8")
            self.assertIn("<title>Calgary Mesh | MeshMonitoring</title>", html)
            self.assertIn('https://github.com/wykweb/yycmesh">GitHub</a>', html)
            self.assertIn('value="client_mute" /><span>Client mute</span>', html)
            self.assertNotIn('value="room"', html)
            self.assertIn("<h3>Custom LongModTurbo settings</h3>", html)
            self.assertIn("Frequency Override = <strong>902.6875 MHz</strong>", html)
            self.assertIn('href="https://yycmesh.com/about"', html)
            for word in ("CoreScope", "Beacon", "Province", "province"):
                self.assertNotIn(word, html)
            for rel, reps in brand_calgary.FILES.items():
                text = (public / rel).read_text(encoding="utf-8")
                for _, new in reps:
                    self.assertIn(new, text, rel)


if __name__ == "__main__":
    unittest.main()
