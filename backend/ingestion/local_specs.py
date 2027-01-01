"""Read the small, line-oriented engineering fixture. No external services."""
import argparse
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

DEFAULT_DOCS = Path(__file__).resolve().parents[2] / "examples" / "engineering" / "docs"
HEADER = re.compile(r"([A-Z0-9]+) \| ([a-z0-9]+) \| ([A-Z0-9]+) \| (current|historical)")
ROW = re.compile(r"\[([A-Za-z0-9-]+)\] (.+)")


@dataclass(frozen=True)
class Passage:
    requirement_id: str
    product: str
    variant: str
    revision: str
    status: str
    text: str
    source: str
    line: int

    def embedding_text(self) -> str:
        return (f"{self.product} {self.variant} revision {self.revision} "
                f"({self.status}): {self.text}")


def load_specs(folder: Path = DEFAULT_DOCS) -> list[Passage]:
    files = sorted(folder.glob("*.txt"))
    if not files:
        raise ValueError(f"No .txt specifications found in {folder}")
    passages = []
    seen = set()
    for path in files:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
        header = HEADER.fullmatch(lines[0].strip()) if lines else None
        if not header:
            raise ValueError(f"{path.name}:1 invalid specification header")
        product, variant, revision, status = header.groups()
        prefix = f"{product}-{variant}-{revision}-"
        start = len(passages)
        for number, raw in enumerate(lines[1:], 2):
            if not raw.strip() or raw.lstrip().startswith("#"):
                continue
            match = ROW.fullmatch(raw.strip())
            if not match or not match[1].startswith(prefix) or not match[1][len(prefix):].isdigit():
                raise ValueError(f"{path.name}:{number} invalid or mismatched requirement")
            rid, text = match.groups()
            if rid in seen:
                raise ValueError(f"{path.name}:{number} duplicate ID {rid}")
            seen.add(rid)
            passages.append(Passage(rid, product, variant, revision, status,
                                    text.strip(), path.name, number))
        if len(passages) == start:
            raise ValueError(f"{path.name} has no requirements")
    return passages


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--docs", type=Path, default=DEFAULT_DOCS)
    args = parser.parse_args()
    records = load_specs(args.docs)
    for passage in records:
        print(json.dumps(asdict(passage), ensure_ascii=False))
    print(f"Loaded {len(records)} requirements from {len({p.source for p in records})} files.")
