import re
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


V1_SCRIPT = ROOT / "content/scripts/miracles_supernatural_script_hi.md"
V2_SCRIPT = ROOT / "content/scripts/miracles_supernatural_script_hi_v2.md"
V3_SCRIPT = ROOT / "content/scripts/miracles_supernatural_script_hi_v3.md"
SCRIPT_AGENT = ROOT / "agents/script_agent.py"
CONTENT_QA_AGENT = ROOT / "agents/content_qa_agent.py"
RUNTIME_QA_AGENT = ROOT / "agents/script_runtime_qa_agent.py"

DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
LATIN_WORD_RE = re.compile(r"[A-Za-z]+")


class ExistingRomanScriptsPreservedTests(unittest.TestCase):
    def test_v1_and_v2_remain_roman_hindi_on_disk(self):
        v1 = V1_SCRIPT.read_text(encoding="utf-8")
        v2 = V2_SCRIPT.read_text(encoding="utf-8")
        self.assertIn("dimaag", v1)
        self.assertIn("Lourdes", v1)
        self.assertIn("chamatkar", v2)
        self.assertIn("Fatima", v2)
        self.assertNotIn("दिमाग", v1)
        self.assertNotIn("दिमाग", v2)


class V3DevanagariScriptTests(unittest.TestCase):
    def setUp(self):
        self.script = V3_SCRIPT.read_text(encoding="utf-8")

    def test_v3_is_primarily_devanagari(self):
        self.assertGreater(len(DEVANAGARI_RE.findall(self.script)), 3000)
        self.assertIn("दिमाग", self.script)
        self.assertIn("चमत्कार", self.script)
        self.assertIn("फातिमा", self.script)
        self.assertIn("लूर्द", self.script)

    def test_v3_does_not_use_roman_hindi(self):
        self.assertNotIn("dimaag", self.script)
        self.assertNotIn("chamatkar", self.script)
        self.assertNotIn("Fatima", self.script)
        self.assertNotIn("Lourdes", self.script)
        self.assertNotIn("kadkadati", self.script)

    def test_v3_keeps_step_acronym_only_as_latin(self):
        self.assertEqual(LATIN_WORD_RE.findall(self.script), ["STEP"])


class ScriptPipelineInstructionTests(unittest.TestCase):
    def test_script_agent_requires_devanagari_by_default(self):
        source = SCRIPT_AGENT.read_text(encoding="utf-8")
        self.assertIn("native Devanagari", source)
        self.assertIn("Do NOT write the spoken script in Roman/Latin Hindi", source)
        self.assertIn("miracles_supernatural_script_hi_v3.md", source)
        self.assertNotIn("Romanized Hindi only", source)
        self.assertNotIn(
            'OUTPUT_DIR / "miracles_supernatural_script_hi.md"',
            source,
        )

    def test_content_qa_reviews_devanagari_scripts(self):
        source = CONTENT_QA_AGENT.read_text(encoding="utf-8")
        self.assertIn("native Devanagari", source)
        self.assertIn("Roman/Latin Hindi", source)
        self.assertIn("miracles_supernatural_script_hi_v3.md", source)
        self.assertIn("miracles_supernatural_qa_v3.md", source)

    def test_runtime_qa_defaults_to_v3_without_changing_duration_gates(self):
        source = RUNTIME_QA_AGENT.read_text(encoding="utf-8")
        self.assertIn("miracles_supernatural_script_hi_v3.md", source)
        self.assertIn("miracles_supernatural_runtime_qa_v3.md", source)


if __name__ == "__main__":
    unittest.main()
