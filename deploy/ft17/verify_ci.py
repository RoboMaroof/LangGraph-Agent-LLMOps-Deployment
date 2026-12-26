"""Check the JUnit report from the first FT17 pull request run."""
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

cases = ET.parse(Path(sys.argv[1])).findall(".//testcase")
skips = {x.get("name") for x in cases if x.find("skipped") is not None}
bad = [x.get("name") for x in cases if x.find("failure") is not None or x.find("error") is not None]
n = sum(x.find("skipped") is not None for x in cases)
print("Collected", len(cases), "Skipped", sorted(skips), "Failed/error", bad)
if len(cases) != 137 or n != 2 or skips != {"test_live", "test_live_ft17"} or bad:
    raise SystemExit("Report differs from the first local baseline. Inspect the workflow log.")
print("First CI baseline matched: 135 passed, 2 expected skips.")
