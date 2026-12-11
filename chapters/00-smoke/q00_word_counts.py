from collections import Counter


def top_words(lines, k=3):
    """Return the k most common lowercase words, ties broken alphabetically."""
    counts = Counter(w for line in lines for w in line.lower().split())
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:k]
