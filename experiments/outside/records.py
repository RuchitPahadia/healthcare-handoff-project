"""Reading the word-by-word labels of the CSIRO/NICTA handover records.

A labels file has one word per line, tab separated, and a blank line between sentences.
The first column is the word. The second last is the label a person gave ("NA" for none).
The last column is another system's guess and is never read.

A piece is a run of neighbouring words of one sentence with the same label.
"""

import re
from pathlib import Path
from typing import NamedTuple


class Piece(NamedTuple):
    heading: str
    text: str
    sentence: int
    start: int  # first word of the piece within the sentence
    end: int    # one past its last word


def parse(content: str) -> list:
    """The sentences of a labels file, each a list of (word, label)."""
    sentences, words = [], []
    for line in content.split("\n"):
        columns = line.rstrip("\r").split("\t")
        if len(columns) >= 3:
            words.append((columns[0], columns[-2]))
        elif words:
            sentences.append(words)
            words = []
    return sentences + [words] if words else sentences


def read(path: Path) -> list:
    return parse(Path(path).read_text(encoding="utf-8-sig"))


def join(words: list) -> str:
    """Words as readable text: no space before punctuation, brackets written back."""
    text = " ".join(words).replace("\\/", "/")
    text = text.replace("-LRB-", "(").replace("-RRB-", ")")
    text = text.replace("``", '"').replace("''", '"')
    text = re.sub(r" +(?=[.,;:!?%)]|(?:'s|'re|'ve|'m|'ll|'d|n't)\b)", "", text)
    return re.sub(r"\( +", "(", text).strip()


def pieces(sentences: list) -> list:
    """Every labelled piece, in the order of the record."""
    found = []
    for number, words in enumerate(sentences):
        start = 0
        for end in range(1, len(words) + 1):
            if end < len(words) and words[end][1] == words[start][1]:
                continue
            if words[start][1] != "NA":
                text = join([word for word, _ in words[start:end]])
                found.append(Piece(words[start][1], text, number, start, end))
            start = end
    return found
