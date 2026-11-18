# Claude Code prompt, 18 Nov 2026: M7b gap rule (model: Opus)

```
Read docs/preregistration_18nov_gaprule.md in full, and tools/run_m7.py.
1. FIRST, before writing any code: git add docs/preregistration_18nov_gaprule.md docs/claude_code_prompts_18nov.md,
   commit "Pre-registration M7b: crowd-vs-analysts gap rule (before any return is computed)", then
   git tag -a prereg-gaprule-2026-11-18 -m "M7b pre-registration" and git push origin main --follow-tags.
   Print the commit hash and tag time. Never edit the pre-registration file afterwards.
2. Write tools/run_m7b.py, reusing the M7 code path (entry/exit, beta hedge, Corwin-Schultz cost, es.rule_report)
   so that the only difference from M7 is the signal and universe defined in the pre-registration. Put any new
   helper in src/kpi/ with a test (e.g. the gap signal on a synthetic row for a level and a percent KPI, and the
   one-trade-per-firm-day rule). Do not change any existing function's behaviour; run_m7.py must still reproduce
   reports/tables/m7_rule_report.csv exactly (check it).
3. Run it once. Write reports/tables/m7b_trades.csv and reports/tables/m7b_rule_report.csv with exactly the
   quantities in the pre-registration (including link 1 and link 2), and the verdict by its decision rule.
   Below 10 trades or 5 weeks in a sample: descriptive only for that sample.
4. Add a "M7b - RESULT" entry to docs/decisions.md (labelled secondary, exploratory, idea formed after A1), one line
   to reports/slides_material/results_summary.md, a backup-slide line to outline.md, and a Q&A answer to qa.md
   ("Could you trade on the disagreement between the crowd and the analysts?"). Whatever the result is, report it.
5. pytest -q must pass. Commit and push. Report: hash, number of trades, the verdict, link 1 and link 2.
```
