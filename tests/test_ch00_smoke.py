from conftest import load

m = load("chapters/00-smoke/q00_word_counts.py")


def test_top_words_ties_alphabetical():
    assert m.top_words(["b a", "a b c"], k=2) == [("a", 2), ("b", 2)]


def test_empty():
    assert m.top_words([]) == []
