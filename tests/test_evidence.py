from tender_analyzer.pages import _locate_quote


def _words(text):
    # Same tuple layout as PyMuPDF's get_text("words"): x0, y0, x1, y1, word, block, line, word_no.
    return [(0, 0, 1, 1, word, 0, 0, n) for n, word in enumerate(text.split())]


PAGE = _words("Η εγγύηση συμμετοχής ανέρχεται στο 2% της εκτιμώμενης αξίας, ποσού 857,00 ευρώ. Λοιποί όροι.")


def test_exact_quote_is_found_despite_edge_quotes_and_case():
    indices, match = _locate_quote(PAGE, "«ανέρχεται στο 2% της ΕΚΤΙΜΩΜΕΝΗΣ αξίας»")
    assert match == "exact"
    assert [PAGE[i][4] for i in indices] == ["ανέρχεται", "στο", "2%", "της", "εκτιμώμενης", "αξίας,"]


def test_quote_with_one_changed_number_is_only_partly_highlighted():
    indices, match = _locate_quote(PAGE, "ανέρχεται στο 2% της εκτιμώμενης αξίας, ποσού 875,00 ευρώ.")
    assert match == "partial"
    assert "875,00" not in [PAGE[i][4] for i in indices]


def test_invented_quote_highlights_nothing():
    assert _locate_quote(PAGE, "Η εγγύηση ορίζεται σε 5.000 ευρώ για κάθε τμήμα") == ([], "not_found")


def test_lone_punctuation_on_the_page_does_not_break_the_match():
    page = _words("Ηλεκτρονική Υποβολή: 12-7-2024, ημέρα , ώρα 15:00")
    indices, match = _locate_quote(page, "Ηλεκτρονική Υποβολή: 12-7-2024, ημέρα , ώρα 15:00")
    assert match == "exact"
    assert page[indices[-1]][4] == "15:00"
