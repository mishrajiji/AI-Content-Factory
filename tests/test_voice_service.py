import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.voice_service import MODEL_CHAR_LIMITS, preprocess_script_for_tts


V1_SCRIPT = ROOT / "content/scripts/miracles_supernatural_script_hi.md"
V2_SCRIPT = ROOT / "content/scripts/miracles_supernatural_script_hi_v2.md"
V3_SCRIPT = ROOT / "content/scripts/miracles_supernatural_script_hi_v3.md"


class PronunciationPreprocessTests(unittest.TestCase):
    def test_lourdes_uses_hindi_place_name(self):
        prepared = preprocess_script_for_tts("Lourdes par healing ke daawon ke records hain.")
        self.assertIn("लूर्द", prepared)
        self.assertNotIn("Lourdes", prepared)

    def test_fatima_accented_and_plain_use_hindi_place_name(self):
        plain = preprocess_script_for_tts("1917 ke Fatima ke daave.")
        accented = preprocess_script_for_tts("1917 ke Fátima ke daave.")
        self.assertIn("फातिमा", plain)
        self.assertIn("फातिमा", accented)
        self.assertNotIn("Fatima", plain)
        self.assertNotIn("Fátima", accented)

    def test_step_is_spelled_letter_by_letter(self):
        prepared = preprocess_script_for_tts("STEP trial hai.")
        self.assertIn("'S'.'T'.'E'.'P'", prepared)
        self.assertNotIn("STEP", prepared)

    def test_lowercase_step_is_not_treated_as_the_acronym(self):
        prepared = preprocess_script_for_tts("Ek step aage.")
        self.assertIn("step", prepared)
        self.assertNotIn("'S'.'T'.'E'.'P'", prepared)

    def test_siddh_uses_devanagari_proven(self):
        prepared = preprocess_script_for_tts("alaukik kaaran siddh nahi hai.")
        self.assertIn("सिद्ध", prepared)
        self.assertNotIn("siddh", prepared)

    def test_english_technical_terms_get_phonetic_hindi(self):
        sample = (
            "Psychology isse apophenia kehti hai. Phir confirmation bias. "
            "Ek udaharan STEP trial hai. Ye intercessory prayer aur heart bypass surgery "
            "ki randomized study thi. Parinaam American Heart Journal mein aaye. "
            "Regression to the mean, placebo effect. Catholic Church. "
            "argument from ignorance. Skeptics extraordinary daawon. laboratory. "
            "Agnostic sthiti. Personal experience. selection effect. agency detection."
        )
        prepared = preprocess_script_for_tts(sample)
        expected = (
            "साइकोलॉजी",
            "अपोफेनिया",
            "कन्फर्मेशन बायस",
            "इंटरसेसरी प्रेयर",
            "हार्ट बायपास सर्जरी",
            "रैंडमाइज्ड स्टडी",
            "अमेरिकन हार्ट जर्नल",
            "रिग्रेशन टू द मीन",
            "प्लासिबो इफेक्ट",
            "कैथोलिक चर्च",
            "आर्ग्यूमेंट फ्रॉम इग्नोरेंस",
            "स्केप्टिक्स",
            "एक्स्ट्राऑर्डिनरी",
            "लैबोरेटरी",
            "एग्नॉस्टिक",
            "पर्सनल एक्सपीरियंस",
            "सिलेक्शन इफेक्ट",
            "एजेंसी डिटेक्शन",
        )
        for alias in expected:
            self.assertIn(alias, prepared)

    def test_preprocess_collapses_blank_lines_but_keeps_meaning(self):
        prepared = preprocess_script_for_tts("Pehli line.\n\n\nDoosri line.")
        self.assertEqual(prepared, "Pehli line.\nDoosri line.\n")

    def test_empty_text_is_unchanged(self):
        self.assertEqual(preprocess_script_for_tts(""), "")
        self.assertEqual(preprocess_script_for_tts("   "), "   ")


class V2ScriptTtsReadinessTests(unittest.TestCase):
    def setUp(self):
        self.original = V2_SCRIPT.read_text(encoding="utf-8")
        self.prepared = preprocess_script_for_tts(self.original)

    def test_v2_file_on_disk_is_not_rewritten_by_preprocess(self):
        on_disk = V2_SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(on_disk, self.original)
        self.assertIn("Fatima", on_disk)
        self.assertIn("Lourdes", on_disk)
        self.assertIn("STEP", on_disk)
        self.assertIn("siddh", on_disk)
        self.assertNotIn("फातिमा", on_disk)
        self.assertNotIn("लूर्द", on_disk)

    def test_v2_tts_text_contains_required_aliases(self):
        self.assertIn("फातिमा", self.prepared)
        self.assertIn("लूर्द", self.prepared)
        self.assertIn("'S'.'T'.'E'.'P'", self.prepared)
        self.assertIn("सिद्ध", self.prepared)
        self.assertNotIn("Fatima", self.prepared)
        self.assertNotIn("Lourdes", self.prepared)
        self.assertNotIn("STEP", self.prepared)
        self.assertNotIn("siddh", self.prepared)

    def test_v2_tts_text_fits_default_model_limit(self):
        limit = MODEL_CHAR_LIMITS["eleven_turbo_v2_5"]
        self.assertLessEqual(len(self.prepared), limit)

    def test_v1_and_v2_scripts_are_both_preprocessable(self):
        v1 = preprocess_script_for_tts(V1_SCRIPT.read_text(encoding="utf-8"))
        self.assertIn("लूर्द", v1)
        self.assertIn("फातिमा", v1)
        self.assertIn("'S'.'T'.'E'.'P'", v1)
        self.assertIn("सिद्ध", v1)


class V3ScriptTtsReadinessTests(unittest.TestCase):
    def setUp(self):
        self.original = V3_SCRIPT.read_text(encoding="utf-8")
        self.prepared = preprocess_script_for_tts(self.original)

    def test_v3_file_on_disk_is_not_rewritten_by_preprocess(self):
        on_disk = V3_SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(on_disk, self.original)
        self.assertIn("फातिमा", on_disk)
        self.assertIn("लूर्द", on_disk)
        self.assertIn("STEP", on_disk)

    def test_v3_tts_text_keeps_devanagari_names_and_spells_step(self):
        self.assertIn("फातिमा", self.prepared)
        self.assertIn("लूर्द", self.prepared)
        self.assertIn("'S'.'T'.'E'.'P'", self.prepared)
        self.assertNotIn("Fatima", self.prepared)
        self.assertNotIn("Lourdes", self.prepared)
        self.assertNotIn("STEP", self.prepared)

    def test_v3_tts_text_fits_default_model_limit(self):
        limit = MODEL_CHAR_LIMITS["eleven_turbo_v2_5"]
        self.assertLessEqual(len(self.prepared), limit)


class VoiceAgentV3WiringTests(unittest.TestCase):
    def test_voice_agent_defaults_to_v3_script_and_audio_path(self):
        source = (ROOT / "agents/voice_agent.py").read_text(encoding="utf-8")
        self.assertIn("miracles_supernatural_script_hi_v3.md", source)
        self.assertIn("miracles_supernatural_hi_v3.mp3", source)
        self.assertNotIn("miracles_supernatural_script_hi_v2.md", source)
        self.assertNotIn("miracles_supernatural_hi_v2.mp3", source)
        self.assertNotIn(
            'SCRIPT_FILE = Path("content/scripts/miracles_supernatural_script_hi.md")',
            source,
        )


if __name__ == "__main__":
    unittest.main()
