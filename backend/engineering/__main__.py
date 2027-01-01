import argparse
import json
from contextlib import closing
from engineering.service import Assistant
from engineering.store import LocalStore

parser = argparse.ArgumentParser(description="Engineering Knowledge Assistant")
parser.add_argument("question")
with_question = parser.parse_args()
with closing(LocalStore()) as store:
    print(json.dumps(Assistant(store).ask(with_question.question), indent=2, ensure_ascii=False))
