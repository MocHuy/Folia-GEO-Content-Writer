"""Vietnamese pure Python tokenizer with clause-bounded bigrams and accent preservation."""

from __future__ import annotations

import re
import unicodedata
from typing import List, Literal

# Clause delimiters: sentence end, comma, semicolon, colon, newline, quotes, dashes
CLAUSE_SPLIT_REGEX = re.compile(r"[\.\?!;:,…\n\r—–\-()\[\]\"'«»“”„]+", re.UNICODE)
WORD_REGEX = re.compile(r"[\w]+", re.UNICODE)

TokenizeMode = Literal["unigram", "unigram+bigram"]


def normalize_vietnamese_text(text: str) -> str:
    """Normalize Unicode to NFC form and lowercase, strictly preserving Vietnamese diacritics."""
    if not text:
        return ""
    return unicodedata.normalize("NFC", text).lower().strip()


class VietnameseTokenizer:
    """Clause-bounded tokenizer with unigram and bigram extraction for BM25.
    
    Keeps all Vietnamese accents intact (e.g. 'cúc', 'sả', 'không').
    Does not cross clause punctuation boundaries when producing bigrams.
    Does not drop stopwords in v1 to preserve negation and critical qualifiers.
    """

    def __init__(self, mode: TokenizeMode = "unigram+bigram") -> None:
        self.mode = mode

    def tokenize(self, text: str, mode: TokenizeMode | None = None) -> List[str]:
        active_mode = mode or self.mode
        normalized = normalize_vietnamese_text(text)
        if not normalized:
            return []

        # Split into independent clauses to prevent boundary-crossing bigrams
        clauses = CLAUSE_SPLIT_REGEX.split(normalized)
        tokens: List[str] = []

        for clause in clauses:
            clause = clause.strip()
            if not clause:
                continue
            words = WORD_REGEX.findall(clause)
            if not words:
                continue

            # Always add unigrams
            tokens.extend(words)

            # Add clause-bounded bigrams if requested
            if active_mode == "unigram+bigram" and len(words) >= 2:
                for i in range(len(words) - 1):
                    tokens.append(f"{words[i]}_{words[i+1]}")

        return tokens


# Module-level convenience functions
_DEFAULT_TOKENIZER = VietnameseTokenizer(mode="unigram+bigram")
_UNIGRAM_TOKENIZER = VietnameseTokenizer(mode="unigram")


def tokenize_vietnamese(text: str, mode: TokenizeMode = "unigram+bigram") -> List[str]:
    """Tokenize Vietnamese text with clause-bounded bigrams and accents intact."""
    if mode == "unigram":
        return _UNIGRAM_TOKENIZER.tokenize(text)
    return _DEFAULT_TOKENIZER.tokenize(text)

