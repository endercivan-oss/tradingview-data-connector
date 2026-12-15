# Weekly research playbook

This is what the scheduled research session does every Saturday, while the
forex market is closed. Its goal is to improve the current strategy version one
proven step at a time and to leave a clear record for the owner, whether the
experiment worked or not.

## Hard rules: never break these

1. **Demo only.** Never trade, connect to, or configure a live (real money)
   account. Never change `fxbot/oanda.py`'s practice-only URL or its `101-`
   account check.
2. **Never loosen safety.** Don't touch the 2% risk cap, the 8 validation
   checks or their thresholds, the version gate in `fxbot/versions.py`, or the
   spread costs. A result only counts if it passes the same tests as before.
3. **One change per week.** Run exactly one experiment. Don't chain changes or
   try several and keep the best (that is curve fitting).
4. **Record everything.** Every experiment goes through
   `python -m fxbot experiment`, so it is saved in `fxbot/versions.json` even
   when it is rejected. Never edit or delete past entries by hand.
5. **Tests stay green.** If code changes, add a test for it and run
   `python -m unittest discover -s tests`. Never skip or weaken a test.
6. **The owner approves.** Push to your own session branch and open a pull
   request against `claude/great-mccarthy-qecroi`. Never merge it yourself and
   never push to `main`.

## When there is no current version

Since the 2026-12-15 data fix, no strategy passes validation, and
`fxbot/versions.json` doesn't exist. Until one passes 8/8, the weekly job is
to **find a base strategy**, not to tune one:

1. Read the latest entries in `research/LOG.md` and their "Next ideas".
2. Before running anything, write a plan file
   `research/PLAN-<date>.md` that states:
   - each experiment
   - its exact value
   - why it is expected to work
   - **at most 3 experiments**
3. Run the experiments with `fxbot.validate.validate(name, pairs, extra=...)`,
   or add data/pairs first if that is the plan. Save the results to
   `research/results-<date>.json`.
4. Log every result in `research/LOG.md`.
5. If one reaches 8/8, start the registry from it with
   `python -m fxbot experiment --init`, after updating `fxbot/winner.json`
   via `python -m fxbot search`. Say clearly that it was 1 of N tests, so it
   still needs at least a month on the demo before any real money.

## Steps (when a current version exists)

1. `pip install -q -r requirements.txt` if pandas is missing.
2. `python -m fxbot research-brief` and read it all: the failing checks, the
   trade memory, and the experiments already tried.
3. Pick **one** hypothesis that the evidence supports. Write it as
   "Observation from the brief → change → expected effect". Prefer, in order:
   - a lever from the brief's list (no code needed);
   - an idea from `research/BABYPIPS.md` (start with its ranked list), or
     another small, general idea from BabyPips-style trading education (for example
     a session or volatility filter) that needs a new lever. Add it as an
     optional setting whose default keeps today's behaviour, with tests, in
     the backtest **and** the live trader so the two stay identical.
4. Don't repeat anything listed under "Experiments already tried".
5. Run it:
   `python -m fxbot experiment --change '{"lever": value}' --hypothesis "..."`
6. Update the "Versions" table in `README.md` with the new row.
7. Append a dated entry to `research/LOG.md` with:
   - the hypothesis
   - the result (accepted/rejected, the numbers)
   - what was learned in one or two plain sentences
   - next week's idea
8. Commit, push, and open the pull request. The title says the outcome, for
   example "Research 2026-12-19: max_bars 20 rejected".

## Reporting

End with a short summary in Turkish for the owner. Cover:

- what was tested
- whether it was accepted
- the score (x/8) and walk-forward R before and after
- whether the strategy is now approved for real money (only at 8/8)

Remind them that even an 8/8 version should run on the demo account for at
least a month before any real money.
