from tekspeak.sentences import sentence_at, split_sentences


def texts(t):
    return [s.text for s in split_sentences(t)]


def test_basic():
    assert texts("Hello world. How are you? Fine!") == ["Hello world.", "How are you?", "Fine!"]


def test_abbreviations_and_initials():
    assert texts("Dr. Smith met J. R. Tolkien. They talked.") == ["Dr. Smith met J. R. Tolkien.", "They talked."]


def test_decimals():
    assert texts("Pi is 3.14 roughly. Yes.") == ["Pi is 3.14 roughly.", "Yes."]


def test_line_breaks_and_quotes():
    assert texts('He said "Go home." Then left.\nNew line without stop\n\nLast') == [
        'He said "Go home."', "Then left.", "New line without stop", "Last"]


def test_offsets_match_text():
    t = "  First one.  Second two!\nThird"
    for s in split_sentences(t):
        assert t[s.start:s.end] == s.text


def test_no_empty_sentences():
    assert texts("") == []
    assert texts("... !!! \n ---") == []


def test_long_sentence_split():
    t = "word " * 300
    ss = split_sentences(t)
    assert len(ss) > 1 and all(len(s.text) <= 400 for s in ss)


def test_sentence_at():
    t = "One. Two. Three."
    ss = split_sentences(t)
    assert sentence_at(ss, 0) == 0
    assert sentence_at(ss, 6) == 1
    assert sentence_at(ss, 12) == 2
    assert sentence_at([], 3) == -1
