"""One development case, not a general-purpose answer evaluator.

Run offline with pytest. Run this file directly for a live /generate check.
"""
import json
import re
import unittest
from urllib.request import Request, urlopen

PROMPT = (
    "Use only the supplied information and cite requirement IDs. "
    "[FT17-base-A-01] Revision A gap is 3.0 mm +/- 0.5 mm. "
    "[FT17-base-B-01] Revision B gap is 4.0 mm +/- 0.5 mm. "
    "What changed and what remained unchanged?"
)
# Verbatim excerpt from the failed manual run, 18 December 2026.
FAILED = """* **Revision A Gap:**  The initial gap was 3.0 mm +/- 0.5 mm. This is unchanged.
* **Revision B Gap:** The initial gap was 4.0 mm +/- 0.5 mm. This is also unchanged.
* **Gap Tolerance:** Both Revision A and Revision B have the same tolerance for their gaps, which is +/- 0.5 mm."""
REFERENCE = (
    "The nominal gap increased from 3.0 mm [FT17-base-A-01] to "
    "4.0 mm [FT17-base-B-01]. The tolerance remained unchanged at ±0.5 mm."
)


def checks(answer):
    """Conservative wording checks for FT17 only. Manually review paraphrases."""
    text = " ".join(answer.lower().replace("*", "").split())
    citations = set(re.findall(r"\[(FT17-[^\]]+)\]", answer))
    return {
        "both_base_citations": citations == {"FT17-base-A-01", "FT17-base-B-01"},
        "increase_3_to_4": bool(re.search(
            r"\bincreas(?:ed|es|e)\b.{0,70}?(?<![\d.])3(?:\.0+)?\s*mm"
            r".{0,70}?(?<![\d.])4(?:\.0+)?\s*mm", text)),
        "same_tolerance": any(
            "tolerance" in sentence and re.search(r"\b(same|unchanged|remains|remained)\b", sentence)
            and re.search(r"(?:±|\+/-)\s*0\.50*\s*mm", sentence)
            for sentence in re.split(r"(?<=[.!?])\s+", text)
        ),
        "no_known_contradiction": not re.search(
            r"this is (?:also )?unchanged|\bgap (?:is |was |remains |remained )?(?:also )?unchanged", text),
    }


class RevisionTest(unittest.TestCase):
    def test_known_failure(self):
        self.assertEqual(checks(FAILED), dict(both_base_citations=False,
                         increase_3_to_4=False, same_tolerance=True,
                         no_known_contradiction=False))

    def test_reference(self):
        self.assertTrue(all(checks(REFERENCE).values()))

    def test_wrong_variant(self):
        self.assertFalse(checks(REFERENCE.replace("base-B", "sport-B"))["both_base_citations"])

    def test_wrong_direction(self):
        self.assertFalse(checks(REFERENCE.replace("increased", "decreased"))["increase_3_to_4"])

    def test_wrong_tolerance(self):
        self.assertFalse(checks(REFERENCE.replace("0.5", "0.7"))["same_tolerance"])


if __name__ == "__main__":
    request = Request("http://127.0.0.1:8000/generate",
                      data=json.dumps({"prompt": PROMPT, "model": "gemma2:2b"}).encode(),
                      headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=135) as response:
        result = json.load(response)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    scores = checks(result["text"])
    print(json.dumps(scores, indent=2))
    if not all(scores.values()):
        raise SystemExit("Review flagged wording or missing evidence. Inspect the answer manually.")
