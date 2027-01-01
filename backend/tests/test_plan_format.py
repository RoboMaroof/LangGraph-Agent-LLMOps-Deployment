import json
import pytest

from evaluation import plan_dataset as ds, plan_format as fmt


class Fake:
    eos_token_id = 1
    wrong_prefix = wrong_call = missing_end = False

    def apply_chat_template(self, messages, *, tools, tokenize, add_generation_prompt):
        assert tools and tokenize and messages[1]["role"] == "user"
        if add_generation_prompt:
            assert len(messages) == 2
            return [8, 9]
        fn = messages[2]["tool_calls"][0]["function"]
        text = "<tool_call>" + json.dumps({} if self.wrong_call else fn) + "</tool_call>"
        return [8, 7 if self.wrong_prefix else 9] + list(map(ord, text)) + ([] if self.missing_end else [1, 10])

    def decode(self, ids, **kwargs):
        return "".join(map(chr, ids))


def test_no_reserved_file_needed(tmp_path):
    root = tmp_path / "pilot"
    ds.export(root)
    (root / "test.jsonl").unlink()
    spec, groups = fmt.load_data(root)
    assert set(groups) == {"train", "validation"}
    for split, rows in groups.items():
        assert fmt.audit(Fake(), spec, rows)["n"] == ds.SIZES[split]
    (root / "train.jsonl").write_bytes(b"changed")
    with pytest.raises(ValueError, match="digest"):
        fmt.load_data(root)


def test_mask():
    ids, labels = fmt.encode(Fake(), {"system": "", "tools": [1]}, ds.build()["train"][0])
    assert labels[:2] == [-100, -100] and labels[2:] == ids[2:]
    assert labels[-1] == 1


@pytest.mark.parametrize("flag", ["wrong_prefix", "missing_end", "wrong_call"])
def test_reject(flag):
    tok = Fake()
    setattr(tok, flag, True)
    with pytest.raises(ValueError):
        fmt.encode(tok, {"system": "", "tools": [1]}, ds.build()["train"][0])
