# TODO

Agreed next steps. Items are removed once done.

## Presentable version
- [x] CLI command: any PDF -> participation sheet (Step 0 + 3 fields + confidence indicators)
- [x] README: field results (rules vs LLM v1 vs v2), retrieval recall, stemming negative result,
      second-look regressions, limitations, dev-set caveat
- [x] README: note that 901882 guarantee amount was correct but scored wrong (Greek number format)
- [x] Push local commits

## Demo
- [x] Evidence view: the PDF page as an image with the quote highlighted
- [x] Example documents, linked to the registry (full tender, summary, EU notice, unreadable PDF)
- [x] Second-look answers shown as "⚠️ χαμηλότερη βεβαιότητα, έλεγξε τη σελίδα"
- [x] Unverified quotes shown as "⚠️ η απόδειξη δεν ταιριάζει ακριβώς, έλεγξε τη σελίδα"
- [x] Show dates and amounts in Greek format on the page ("851.000,00 €", "12/07/2024, 15:00")
- [x] AGPL source link on the page
- [x] Deployed on Streamlit Community Cloud (shared Groq key; rate limits reported on the page)
- [x] Show a fixed Greek explanation per document label instead of the model's English reason

## Test set (new 2025-2026 documents)
- [x] Label with the same guidelines, evaluate once, no tuning afterwards
- [x] Add metric: wrong value instead of abstention (missed by the v2 decision criterion)

## Optional
- [ ] Values that appear only in tables (4 of 5 test-set field errors)
- [ ] Step 0 rule for the eForms layout of EU notices (all 3 passed on the test set)
- [ ] Demo tabs: "how it was found" (retrieved pages, second look) and "how well it works"
- [ ] Remaining 4 fields
- [ ] "Παραπέμπει αλλού" handling for summaries
- [ ] Pydantic for LLM answer validation
- [ ] Snowball Greek stemmer / embeddings for retrieval
