# AI judgment

**Where AI helped.** Claude (an AI model) profiled the data, wrote the SQL, Python, dashboard, and drafted this report and the memo.

**How the output was checked.**
- The 12 answers are computed in DuckDB SQL and re-computed by a separate pandas script (`tests/crosscheck.py`).
- Timezone fix: with it, there are 0 night orders before launch. Without it, 3,483 appear before night delivery existed.
- All 10,005 valid refunds link to a delivered order, each stamped exactly 6 hours later.
- Experiment: sample ratio, city mix and pre-launch behaviour were compared before reading any effect.

**One place AI was wrong.** Its first duplicate check compared whole raw rows and found 1,133 duplicates. That undercounts badly: many copies differ only in city spelling or in UTC vs IST time. After fixing both first, the count is 3,702.

**Still a judgment call.** Signup date differs slightly between groups (about 3 days, p=0.009). Adjusting for signup date and pre-launch orders leaves the results essentially unchanged.
