"""Web demo: upload a Greek tender PDF and get its participation sheet.

Run locally with: streamlit run streamlit_app.py
"""

import hashlib
import os
import tempfile

import streamlit as st
from openai import RateLimitError

from tender_analyzer.document_check import make_client
from tender_analyzer.sheet import (
    DOCUMENT_NAMES,
    FIELD_NAMES,
    FULL_TENDER,
    analyze,
    field_text,
    indicator,
)

st.set_page_config(page_title="Greek Tender Analyzer", page_icon="📄")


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
        st.warning(f"Το έγγραφο δεν ήταν δυνατό να κριθεί: {check.reason}")
        return False
    name = DOCUMENT_NAMES.get(check.label, check.label)
    page = f" (σελ. {check.evidence_page})" if check.evidence_page else ""
    if check.label != FULL_TENDER:
        st.error(f"⛔ Το έγγραφο είναι **{name}**{page}, όχι πλήρης διακήρυξη.")
        st.write(f"Λόγος: {check.reason}")
        st.info("Τα πεδία δεν εξάγονται: η ακρίβειά τους μετρήθηκε μόνο σε πλήρεις διακηρύξεις.")
        return False
    st.success(f"✅ Πλήρης διακήρυξη{page}")
    if not check.quotes_verified:
        st.warning("⚠️ Η απόδειξη του ελέγχου δεν ταιριάζει ακριβώς με το κείμενο.")
    return True


def show_field(answer, quote_ok):
    with st.container(border=True):
        st.markdown(f"**{FIELD_NAMES[answer.field]}**")
        text = field_text(answer)
        if answer.status is None or answer.page is None:
            st.markdown(text)
            return
        st.markdown(f"### {text}")
        confident, message = indicator(answer, quote_ok)
        line = f"Σελίδα {answer.page}"
        if confident:
            st.caption(f"{line} · {message} η παράθεση βρέθηκε αυτούσια στη σελίδα")
        else:
            st.caption(line)
            st.warning(message)
        st.markdown(f"> «{answer.quote}»")


st.title("📄 Greek Tender Analyzer")
st.write(
    "Ανέβασε το PDF μιας διακήρυξης δημόσιου διαγωνισμού. Το εργαλείο ελέγχει αν "
    "είναι πλήρης διακήρυξη και βρίσκει **προθεσμία**, **εκτιμώμενη αξία** και "
    "**εγγύηση συμμετοχής**, με τη σελίδα και την ακριβή φράση από την οποία βγήκε κάθε απάντηση."
)
st.caption(
    "Βοηθά τον άνθρωπο που ελέγχει, δεν τον αντικαθιστά. Σε 15 νέα, άγνωστα έγγραφα "
    "τα πεδία ήταν σωστά στο 79% των περιπτώσεων, χωρίς καμία επινοημένη τιμή."
)

uploaded = st.file_uploader("PDF διακήρυξης", type="pdf")
if uploaded is None:
    st.stop()

pdf_bytes = uploaded.getvalue()
# Streamlit reruns the whole script on every interaction; the result is kept per
# file so the same PDF is never sent to the model twice in a session.
digest = hashlib.sha256(pdf_bytes).hexdigest()
if st.session_state.get("digest") != digest:
    try:
        st.session_state.analysis = run_analysis(pdf_bytes)
        st.session_state.digest = digest
    except RateLimitError:
        st.error("Εξαντλήθηκε προσωρινά το δωρεάν όριο του μοντέλου. Δοκίμασε ξανά σε λίγα λεπτά.")
        st.stop()

analysis = st.session_state.analysis
if show_check(analysis.check):
    for answer in analysis.fields:
        show_field(answer, analysis.quote_ok[answer.field])
    tokens = analysis.tokens
    st.caption(f"Tokens: {tokens}" + (" (όλα από την cache)" if tokens == 0 else ""))
