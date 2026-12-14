"""Unit tests for Vietnamese pure Python tokenizer (N3.2)."""

import pytest
from backend.domains.knowledge.retrieval.tokenizer import (
    VietnameseTokenizer,
    normalize_vietnamese_text,
    tokenize_vietnamese,
)


def test_normalize_preserves_vietnamese_diacritics():
    raw = "Trà Cúc Mộc, Vị Ấm, Sả Sấy 100%!"
    normalized = normalize_vietnamese_text(raw)
    assert "cúc" in normalized
    assert "mộc" in normalized
    assert "ấm" in normalized
    assert "sả" in normalized
    # Must NOT strip diacritics
    assert "cuc" not in normalized.split()


def test_clause_bounded_bigrams_do_not_cross_punctuation():
    text = "trà Cúc Mộc, không chứa đường. Uống nóng?"
    tokens = tokenize_vietnamese(text, mode="unigram+bigram")

    # Inside clause 1: "trà cúc mộc" -> unigrams and bigrams
    assert "trà" in tokens
    assert "cúc" in tokens
    assert "mộc" in tokens
    assert "trà_cúc" in tokens
    assert "cúc_mộc" in tokens

    # Inside clause 2: "không chứa đường"
    assert "không" in tokens
    assert "chứa" in tokens
    assert "đường" in tokens
    assert "không_chứa" in tokens
    assert "chứa_đường" in tokens

    # Boundary crossing bigrams must NOT exist!
    assert "mộc_không" not in tokens  # separated by comma
    assert "đường_uống" not in tokens  # separated by period


def test_stopwords_are_preserved_in_v1():
    # Negation words like 'không', 'chưa' are crucial for fact checking
    text = "không chữa được bệnh, chưa có kiểm nghiệm"
    tokens = tokenize_vietnamese(text, mode="unigram")
    assert "không" in tokens
    assert "chưa" in tokens
    assert "được" in tokens


def test_tokenizer_ablation_modes():
    text = "hoa cúc sấy khô"
    unigrams_only = tokenize_vietnamese(text, mode="unigram")
    assert unigrams_only == ["hoa", "cúc", "sấy", "khô"]

    with_bigrams = tokenize_vietnamese(text, mode="unigram+bigram")
    assert "hoa_cúc" in with_bigrams
    assert "cúc_sấy" in with_bigrams
    assert "sấy_khô" in with_bigrams
    assert len(with_bigrams) == 4 + 3  # 4 unigrams + 3 bigrams


def test_empty_and_whitespace_inputs():
    assert tokenize_vietnamese("") == []
    assert tokenize_vietnamese("   \n\t  ") == []
    assert tokenize_vietnamese("!@#$%^&*()") == []

