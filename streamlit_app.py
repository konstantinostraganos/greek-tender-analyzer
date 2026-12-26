"""Web demo: upload a Greek tender PDF and get its participation sheet.

Run locally with: streamlit run streamlit_app.py
"""

import hashlib
import html
import os
import re
import tempfile

import streamlit as st
from dotenv import load_dotenv
from openai import RateLimitError

from tender_analyzer.document_check import make_client
from tender_analyzer.pages import render_evidence
from tender_analyzer.sheet import (
    DOCUMENT_NAMES,
    FIELD_NAMES,
    FULL_TENDER,
    analyze,
    field_text,
    indicator,
)

# Wide, so each answer can sit next to the page it was taken from.
st.set_page_config(page_title="Greek Tender Analyzer", page_icon="📄", layout="wide")

REPO_URL = "https://github.com/konstantinostraganos/greek-tender-analyzer"
TEST_SET_URL = f"{REPO_URL}#test-set-newer-unseen-documents"
# Public download link of a notice's attachment in the official registry.
REGISTRY_PDF_URL = "https://cerpp.eprocurement.gov.gr/khmdhs-opendata/notice/attachment/{adam}"

# Linked, not stored: the documents stay on the registry's server, so the repository
# redistributes no document. One example per behaviour worth seeing.
EXAMPLES = [
    ("24PROC014901882", "Πλήρης διακήρυξη",
     "τρία πεδία με επισημασμένη απόδειξη· η εγγύηση βρίσκεται σε δεύτερη αναζήτηση"),
    ("24PROC014472491", "Περίληψη διακήρυξης",
     "αναγνωρίζεται ως περίληψη και η ανάλυση σταματά"),
    ("24PROC014109363", "Ευρωπαϊκό έντυπο (TED)",
     "αναγνωρίζεται ως ευρωπαϊκό έντυπο, όχι διακήρυξη"),
    ("24PROC014975454", "Διακήρυξη με χαλασμένη γραμματοσειρά",
     "το κείμενο δεν διαβάζεται αξιόπιστα, οπότε το εργαλείο δεν απαντά"),
]

# Fixed Greek explanations: the model's own reason is in English and varies from run
# to run, while the label is what was evaluated, so the label decides the wording.
LABEL_EXPLANATIONS = {
    "summary": "Είναι περίληψη: οι όροι συμμετοχής βρίσκονται στην πλήρη διακήρυξη, που είναι άλλο έγγραφο.",
    "eu_notice": "Είναι το ευρωπαϊκό έντυπο προκήρυξης (TED): δίνει βασικά στοιχεία, αλλά οι όροι "
                 "συμμετοχής βρίσκονται στη διακήρυξη.",
    "extension": "Είναι ανακοίνωση παράτασης προθεσμίας για διαγωνισμό που έχει ήδη προκηρυχθεί.",
    "decision": "Είναι απόφαση της αναθέτουσας αρχής, όχι η ίδια η διακήρυξη.",
    "other": "Δεν είναι διακήρυξη, για παράδειγμα διευκρινίσεις ή άλλο συνοδευτικό έγγραφο.",
}

ISO_DATE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})(?: (\d{2}:\d{2}))?$")
# Two or more decimals: the model copies amounts such as 27999.99996 as written.
PLAIN_AMOUNT = re.compile(r"^\d+\.\d{2,}$")
# A plain amount inside a longer answer, e.g. the 15820.00 of "2% / 15820.00",
# but not a percentage or part of a longer number.
EMBEDDED_AMOUNT = re.compile(r"(?<![\d.,])(\d+\.\d{2})(?![\d%])")
GREEK_AMOUNT_EURO = re.compile(r"(\d{1,3}(?:\.\d{3})*,\d{2})\s*€")


@st.cache_resource
def get_client():
    # One client per server process: it holds no per-user state, and creating it
    # on every rerun would reload the API key for nothing.
    return make_client()


def run_analysis(pdf_bytes):
    # extract_pages expects a path, and the measured pipeline is not changed for
    # the demo, so the upload is written to a temporary file that is removed after.
    handle = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
    try:
        handle.write(pdf_bytes)
        # Closed before reading: on Windows an open temporary file cannot be reopened.
        handle.close()
        with st.status("Ανάλυση της διακήρυξης…", expanded=True) as status:
            analysis = analyze(handle.name, get_client(), progress=st.write)
            status.update(label="Η ανάλυση ολοκληρώθηκε", state="complete", expanded=False)
        return analysis
    finally:
        os.unlink(handle.name)


def show_check(check):
    if check.label is None:
        st.warning(
            "Το έγγραφο δεν ήταν δυνατό να κριθεί: το κείμενό του δεν διαβάζεται αξιόπιστα, "
            "για παράδειγμα σαρωμένες σελίδες ή χαλασμένη γραμματοσειρά. Το εργαλείο "
            "προτιμά να μην απαντήσει παρά να μαντέψει."
        )
        return False
    name = DOCUMENT_NAMES.get(check.label, check.label)
    page = f" (σελ. {check.evidence_page})" if check.evidence_page else ""
    if check.label != FULL_TENDER:
        st.error(f"⛔ Το έγγραφο είναι **{name}**{page}, όχι πλήρης διακήρυξη.")
        st.write(LABEL_EXPLANATIONS.get(check.label, ""))
        # Shown only when the code confirmed the sentence is really in the document.
        if check.refers_elsewhere_quote and check.quotes_verified:
            st.write("Το έγγραφο γράφει:")
            show_quote(check.refers_elsewhere_quote)
        st.info("Τα πεδία δεν εξάγονται: η ακρίβειά τους μετρήθηκε μόνο σε πλήρεις διακηρύξεις.")
        return False
    st.success(f"✅ Πλήρης διακήρυξη{page}")
    if not check.quotes_verified:
        st.warning("⚠️ Η απόδειξη του ελέγχου δεν ταιριάζει ακριβώς με το κείμενο.")
    return True


def show_field(answer, quote_ok, pdf_bytes):
    with st.container(border=True):
        text = display_value(answer, field_text(answer))
        if answer.status is None or answer.page is None:
            st.markdown(f"**{FIELD_NAMES[answer.field]}**")
            st.markdown(text)
            return
        answer_column, evidence_column = st.columns([2, 3], gap="large")
        with answer_column:
            st.markdown(f"**{FIELD_NAMES[answer.field]}**")
            st.markdown(f"### {text}")
            confident, message = indicator(answer, quote_ok)
            line = f"Σελίδα {answer.page}"
            if confident:
                st.caption(f"{line} · {message} η παράθεση βρέθηκε αυτούσια στη σελίδα")
            else:
                st.caption(line)
                st.warning(message)
            show_quote(answer.quote)
        with evidence_column:
            show_evidence(pdf_bytes, answer)


@st.cache_data(show_spinner=False)
def evidence_image(pdf_bytes, page_number, quote, crop):
    # Cached per file, page and quote, so reruns triggered by any click reuse it.
    return render_evidence(pdf_bytes, page_number, quote, crop=crop)


EVIDENCE_CAPTIONS = {
    "exact": "Η φράση επισημασμένη πάνω στη σελίδα {page} του PDF.",
    "partial": "Επισημαίνεται το κομμάτι της φράσης που εντοπίστηκε στη σελίδα {page}.",
    "not_found": "Η φράση δεν εντοπίστηκε οπτικά στη σελίδα {page}· φαίνεται ολόκληρη η σελίδα.",
}


def show_evidence(pdf_bytes, answer):
    image, match = evidence_image(pdf_bytes, answer.page, answer.quote, crop=True)
    st.image(image, width="stretch")
    st.caption(EVIDENCE_CAPTIONS[match].format(page=answer.page))
    # Without a match the image above already is the whole page.
    if match != "not_found":
        with st.expander("Δες ολόκληρη τη σελίδα"):
            full_page, _ = evidence_image(pdf_bytes, answer.page, answer.quote, crop=False)
            st.image(full_page, width="stretch")


def show_quote(text):
    """Show a sentence from the document exactly as written.

    The text comes from whatever PDF was uploaded, so it is escaped and kept out of
    Markdown: otherwise addresses become clickable links and symbols such as * or #
    change the page, while the evidence must appear unaltered.
    """
    st.markdown(
        '<div style="border-left: 3px solid #d0d0d0; padding: 0.25rem 0 0.25rem 1rem; '
        f'color: #6b6b6b; margin: 0.5rem 0 1rem 0;">«{html.escape(text)}»</div>',
        unsafe_allow_html=True,
    )


def greek_amount(plain):
    whole, cents = plain.split(".")
    return f"{int(whole):,}".replace(",", ".") + f",{cents} €"


def display_value(answer, text):
    """Show dates and amounts the way a Greek reader writes them.

    Only the display changes: the pipeline keeps its normalized values, which are
    what the evaluation scored.
    """
    if answer.field == "deadline":
        match = ISO_DATE.match(text)
        if match:
            year, month, day, time = match.groups()
            return f"{day}/{month}/{year}" + (f", {time}" if time else "")
        return text
    if PLAIN_AMOUNT.match(text):
        return greek_amount(text)
    text = EMBEDDED_AMOUNT.sub(lambda m: greek_amount(m.group(1)), text)
    # The model sometimes copies an amount already in Greek format: only the spacing
    # before the euro sign is evened out.
    return GREEK_AMOUNT_EURO.sub(lambda m: f"{m.group(1)} €", text)


def show_sidebar():
    with st.sidebar:
        st.header("Πώς δουλεύει")
        st.markdown(
            "1. **Έλεγχος εγγράφου:** είναι πλήρης διακήρυξη ή περίληψη, παράταση, "
            "ευρωπαϊκό έντυπο; Αν δεν είναι, σταματά.\n"
            "2. **Εύρεση σελίδων:** για κάθε πεδίο βρίσκει τις 3 πιο σχετικές σελίδες (BM25).\n"
            "3. **Ανάγνωση:** ένα LLM (gpt-oss-120b) απαντά μόνο από αυτές τις σελίδες "
            "και πρέπει να αντιγράψει τη φράση από την οποία βγήκε η απάντηση.\n"
            "4. **Έλεγχος απόδειξης:** ο κώδικας ελέγχει ότι η φράση υπάρχει αυτούσια στη σελίδα."
        )

        st.header("Πόσο αξιόπιστο είναι")
        # The figures come from the README; the context sits next to the headline
        # number, because a bare percentage hides what kind of errors remain.
        st.markdown(
            "Μετρημένο σε **15 νέα έγγραφα** (Δεκ 2025 – Νοε 2026) που το εργαλείο "
            "δεν είχε δει ποτέ:\n"
            "- **0** επινοημένες τιμές και **0** πεδία που υπήρχαν αλλά χάθηκαν\n"
            "- σωστή σελίδα σε **20 από 21** απαντήσεις\n"
            "- **19 από 24** πεδία απολύτως σωστά (79%). Από τα 5 υπόλοιπα, τα 3 ήταν "
            "ελλιπή (το ποσοστό της εγγύησης χωρίς το ποσό) και 1 θέμα μορφής."
        )
        st.caption(
            "Γνωστές αδυναμίες: τιμές που υπάρχουν μόνο σε πίνακες, και τα νέα "
            "ευρωπαϊκά έντυπα (eForms), που ο έλεγχος εγγράφου δεν αναγνωρίζει ακόμα."
        )


def show_highlights():
    # dev 30 + test 15 documents; quotes 48/49 + 20/21 verified; no invented value in either set.
    first, second, third = st.columns(3)
    first.metric("Έγγραφα αξιολογήθηκαν", "45")
    second.metric("Επινοημένες τιμές", "0")
    third.metric("Αποδείξεις επαληθευμένες", "68 / 70")


def show_footer():
    # The app uses PyMuPDF under the AGPL, which requires offering the source code
    # to everyone who uses the app over a network; one discreet line is enough.
    st.divider()
    st.caption(
        f"[Μεθοδολογία και αποτελέσματα]({TEST_SET_URL}) · "
        f"Ανοιχτός κώδικας (AGPL-3.0): [GitHub]({REPO_URL})"
    )


def show_what_you_get():
    st.info(
        "**Τι θα πάρεις:** αν το έγγραφο είναι πλήρης διακήρυξη, την προθεσμία υποβολής, "
        "την εκτιμώμενη αξία χωρίς ΦΠΑ και την εγγύηση συμμετοχής. Για καθένα, τη σελίδα "
        "και την ακριβή φράση, ώστε να το ελέγξεις σε δευτερόλεπτα. Αν δεν είναι πλήρης "
        "διακήρυξη, θα σου πει τι είναι και γιατί."
    )
    st.markdown("**Δεν έχεις PDF;** Κατέβασε ένα από τα παρακάτω από το ΚΗΜΔΗΣ και ανέβασέ το:")
    st.markdown("\n".join(
        f"- [{title}]({REGISTRY_PDF_URL.format(adam=adam)}): {what}"
        for adam, title, what in EXAMPLES
    ))
    st.caption(
        "Τα έγγραφα ανοίγουν από τον επίσημο server του Κεντρικού Ηλεκτρονικού Μητρώου "
        "Δημοσίων Συμβάσεων (ΚΗΜΔΗΣ), με άδεια CC BY 4.0."
    )


show_sidebar()
st.title("📄 Greek Tender Analyzer")
st.write(
    "Ανέβασε το PDF μιας διακήρυξης δημόσιου διαγωνισμού. Το εργαλείο ελέγχει αν "
    "είναι πλήρης διακήρυξη και βρίσκει **προθεσμία**, **εκτιμώμενη αξία** και "
    "**εγγύηση συμμετοχής**, με τη σελίδα και την ακριβή φράση από την οποία βγήκε κάθε απάντηση."
)
st.caption(
    "Κάθε απάντηση έρχεται με τη σελίδα και την ακριβή φράση του εγγράφου, ελεγμένη "
    "αυτόματα. Δεν επινοεί τιμές: όταν κάτι δεν υπάρχει, το λέει. Βοηθά τον άνθρωπο "
    "που ελέγχει, δεν τον αντικαθιστά."
)
show_highlights()

# Locally the key comes from .env; on Streamlit Cloud the secrets are already in the
# environment and there is no .env, so this does nothing there.
load_dotenv()
# Without a key every upload would fail deep inside the client with a KeyError;
# saying so up front makes a missing deployment secret obvious.
if not os.environ.get("GROQ_API_KEY"):
    st.error(
        "Λείπει το κλειδί του Groq (GROQ_API_KEY). Τοπικά μπαίνει στο αρχείο .env, "
        "στο Streamlit Cloud στα Secrets της εφαρμογής."
    )
    show_footer()
    st.stop()

uploaded = st.file_uploader("PDF διακήρυξης", type="pdf")
if uploaded is None:
    show_what_you_get()
    show_footer()
    st.stop()

pdf_bytes = uploaded.getvalue()
# Streamlit reruns the whole script on every interaction; the result is kept per
# file so the same PDF is never sent to the model twice in a session.
digest = hashlib.sha256(pdf_bytes).hexdigest()
if st.session_state.get("digest") != digest:
    try:
        st.session_state.analysis = run_analysis(pdf_bytes)
        st.session_state.digest = digest
        # Kept in memory, never on disk, to draw the evidence pages.
        st.session_state.pdf_bytes = pdf_bytes
    except RateLimitError:
        st.error("Εξαντλήθηκε προσωρινά το δωρεάν όριο του μοντέλου. Δοκίμασε ξανά σε λίγα λεπτά.")
        st.stop()

analysis = st.session_state.analysis
if show_check(analysis.check):
    for answer in analysis.fields:
        show_field(answer, analysis.quote_ok[answer.field], st.session_state.pdf_bytes)
    tokens = analysis.tokens
    st.caption(f"Tokens: {tokens}" + (" (όλα από την cache)" if tokens == 0 else ""))

show_footer()
