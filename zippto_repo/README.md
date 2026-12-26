# Zippto Night Owl

- **Report:** [docs/REPORT.pdf](docs/REPORT.pdf)  ·  **CFO memo:** [docs/CFO_MEMO.md](docs/CFO_MEMO.md)
- **SQL:** [sql/01_clean.sql](sql/01_clean.sql), [sql/02_questions.sql](sql/02_questions.sql)
- **Dashboard:** `streamlit run app.py`

## Rebuild
Unzip the competition dataset, then:

    pip install -r requirements.txt -r requirements-build.txt
    python build.py <dataset folder>
    python tests/crosscheck.py <dataset folder>
    python make_report.py

## Assumptions
- Margin follows the cost sheet; refunds are shown separately as a sensitivity.
- Refunds are assigned to the original order's time and city.
- Duplicates are counted before test orders are removed (3,702, including test-order copies).
