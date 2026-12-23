# Model benchmarks for the PWC router (collected 2026-10-13)

## How to read this file

- A cell shows "value (I)" or "value (V)" and a footnote number in square brackets.
- **(I)** = independent source (Artificial Analysis, Vals AI, Scale SWE-bench Pro leaderboard, ARC Prize, Cursor's CursorBench, Bug Hunt Bench, ReviewBench, Collinear, Proximal).
- **(V)** = vendor source (the model maker's own announcement, system card or model card).
- An empty cell (—) means I found no number. I did not guess or interpolate any value.
- Effort setting is in the row label. A cell that used a different effort names that effort in the cell.
- "Relayed" footnotes: I read the number on a BenchLM aggregator page (benchlm.ai, updated 2026-10-13). BenchLM names the original source, and the footnote gives that original URL. I did not open the original page for these numbers. For relayed Artificial Analysis numbers, BenchLM does not state the effort setting.
- Artificial Analysis (AA) numbers come from the AA Intelligence Index **v4.3.2**. Its ten parts are AA-Briefcase v1.1, GDPval-AA v2.1, AutomationBench-AA, Terminal-Bench 4.0, SciCode, Humanity's Last Exam, GDP.pdf, CritPt, AA-Omniscience and AA-LCR v1.1. AA rounds to whole numbers on comparison pages.

### Important caveats

- **Antigravity models (Opus 4.6, Sonnet 4.6):** AA shows them only as "Non-reasoning, High", and marks the index value as *estimated* ("independent evaluation forthcoming"). The Antigravity CLI may serve a thinking variant. So their AA numbers probably understate them.
- **gpt-5.5:** AA lists two variants. "GPT-5.5 (xhigh)" scores 38. "GPT-5.5 Instant (June 2026)" scores 26. I used xhigh, because Codex serves the reasoning model.
- **Grok 4.7 Fast / grok-4.7-build-fast:** I found no benchmark of any kind, independent or vendor. One secondary blog says the Fast variant is about twice as fast and is limited to Cursor and Grok Build.
- **Conflicts I resolved:** BenchLM lists an AA Intelligence Index of 58.9 for GPT-5.6 Sol and attributes it to OpenAI. The AA page itself shows 47 (Max). I used 47. A Vellum blog claims AA scores of 61.2 (GPT-6 Astra) and 65.7 (Fable 5.1). The AA pages show 53 and 53. I used the AA pages.
- **SWE-bench Verified is archived.** Vals AI calls it archived. No current-generation model (Fable 5.1, Opus 5.5, Sonnet 5.5, any GPT-6) has an independent Verified score.
- **Aider Polyglot:** I found no 2026 result for any listed model.
- **LMArena** (arena.ai) blocked my fetch (HTTP 403). So the file has no human-preference writing scores.

---

## Table 1. Agentic coding (implementation)

Columns:
- **AA-II** = AA Intelligence Index v4.3.2 (composite; 25% agentic, 25% coding).
- **AA TB4** = Terminal-Bench 4.0 (66 tasks), run by AA with mini-swe-agent, pass@1 over 3 repeats.
- **TB vendor** = Terminal-Bench as the vendor reports it (version in cell).
- **TB2.1 Vals** = Terminal-Bench 2.1 run by Vals AI.
- **SWE-V** = SWE-bench Verified (Vals AI, mini-swe-agent unless noted; or vendor).
- **SWE-Pro** = SWE-bench Pro (Scale public leaderboard = I; vendor = V).
- **Cursor 4.0** = CursorBench 4.0 (Cursor, released 2026-09-10, page updated 2026-10-07).
- **AA Coding** = AA Coding Index (relayed, effort not stated).
- **LCB Vals** = LiveCodeBench run by Vals AI (relayed).
- **FrontierSWE** = Proximal FrontierSWE v2 (relayed). **DeepSWE** = DeepSWE (vendor unless noted).

| Model (effort) | AA-II | AA TB4 | TB vendor | TB2.1 Vals | SWE-V | SWE-Pro | Cursor 4.0 | AA Coding | LCB Vals | FrontierSWE v2 | DeepSWE |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Claude Fable 5.1 (Max) | 53 (I) [3] | 52 (I) [3] | TB4.0: 55.8 (V) [18] | 85.0 (I) [31] | — | 81.2 (V) [20] | 51.8 (I) [15] | 81.6 (I) [32] | 90.5 (I) [31] | 56.3 (I) [35] | 67.4 (V) [20] |
| Claude Opus 5.5 (Max) | 58 (I) [1]; xhigh 56 (I) [10] | 59.6 (I) [12]; xhigh 59.6 (I) [12] | TB4.0 xhigh: 66.4 (V) [18] | — | — | 89.9 (V) [19] | 57.8 (I) [15]; high 56.0 (I) [15] | — | — | 62.3 (I) [35] | 74.2 (V) [19] |
| Claude Sonnet 5.5 (Max) | 56 (I) [2] | 63.6 (I) [12] | TB4.0: 70.6 (V) [21] | — | — | 81.3 (V) [21] | 55.5 (I) [15]; xhigh 53.1 (I) [15] | — | — | 61.9 (I) [35] | 71.0 (V) [21] |
| Claude Opus 4.6 (AA: Non-reasoning High, estimated) | 26* (I) [7] | — | TB2.0: 65.4 (V) [26] | — | Thinking: 78.2 (I) [13]; 80.8 (V) [26] | Thinking: 51.9 (I) [14] | — | — | — | — | — |
| Claude Sonnet 4.6 (AA: Non-reasoning High, estimated) | 25* (I) [7] | — | TB2.0: 59.1 (V) [27] | 57.3 (I) [31] | 77.4 (I) [13]; 79.6 (V) [27] | — | — | — | 82.1 (I) [31] | — | — |
| gpt-6-astra (Max) | 53 (I) [1] | 59 (I) [1] | TB4.0 high: 57.9 (V) [18] | 87.3 (I) [31] | — | — | — | 76.9 (I) [32] | — | 65.5 (I) [35] | 74.1 (V) [22] |
| gpt-6.1-sol (Max) | 52 (I) [3] | 56 (I) [3] | — | — | — | — | — | — | — | — | 71.9 (V) [36] |
| gpt-6-sol (Max) | 48 (I) [4] | 44 (I) [4] | — | — | — | — | — | — | — | — | 68.8 (V) [36] |
| gpt-6-luna (Max) | 38 (I) [5] | 13 (I) [5] | — | — | — | — | — | — | — | — | 66.6 (V) [36] |
| gpt-5.6-sol (Max) | 47 (I) [5] | 40 (I) [5] | TB4.0: 37.3 (V) [18]; TB2.1: 91.9 (V) [23] | 85.8 (I) [31] | 96.2 (I) [13] | 64.6 (V) [23] | 41.7 (I) [15] | 77.4 (I) [32] | 82.6 (I) [31] | 32.2 (I) [35] | 72.7 (V) [23] |
| gpt-5.5 (xhigh) | 38 (I) [9] | 15 (I) [9] | TB2.0: 82 (I, official leaderboard) [37] | 76.4 (I) [31] | 82.6 (I) [13]; Codex harness 76.4 (I) [13] | 58.6 (V) [24] | — | 74.9 (I) [32] | 85.3 (I) [31] | — | — |
| gpt-oss-120b (High) | 12 (I) [8] | 0 (I) [8] | — | — | 33.6 (I) [13]; 62.4 (V) [25] | 16.2 (I) [14] | — | 30.4 (I) [32] | — | — | — |
| grok-4.7 (xhigh) | 46 (I) [2]; high 46, low 42 (I) [10] | 26 (I) [2] | TB4.0: 38.0 (V) [28] | 73.4 (I) [31] | — | — | 46.3 (I) [15] | — | — | 29.5 (I) [35] | 71.0 (V) [28] |
| grok-4.7-build-fast | — | — | — | — | — | — | — | — | — | — | — |
| grok-4.6 (High) | 44 (I) [6] | 21 (I) [6] | — | 78.3 (I) [31] | 95.6 (I) [13] | — | xhigh 41.4 (I) [15]; high 40.4 (I) [15] | 76.8 (I) [32] | 88.2 (I) [31] | 25.3 (I) [35] | 65.9 (V) [28] |
| grok-4.5 (High) | 39 (I) [6] | 11 (I) [6] | TB2.1: 83.3 (V) [29] | 67.8 (I) [31] | 86.6 (I) [13] | 64.7 (V) [29] | — | 72.5 (I) [32] | 87.4 (I) [31] | — | 53 (V) [29] |
| gemini-3.8-flash (High) | 41 (I) [10] | 20 (I) [4] | TB4.0: 19.1 (V) [30] | 81.3 (I) [31] | 80.0 (I) [13] | — | 39.6 (I) [15] | 76.3 (I) [32] | 89.5 (I) [31] | 19.6 (I) [35] | 73.8 (I) [39] |
| gemini-3.8-flash (Medium) | 40 (I) [10] | — | — | — | — | — | 37.3 (I) [15] | — | — | — | — |
| gemini-3.8-flash (Low) | 33 (I) [10] | — | — | — | — | — | — | — | — | — | — |
| gemini-3.1-pro-preview (reference) | 30 (I) [8] | 4 (I) [8] | — | 70.8 (I) [31] | 78.8 (I) [13] | Thinking: 46.1 (I) [14] | — | 68.8 (I) [32] | 88.5 (I) [31] | — | — |

Extra: AA "Terminal-Bench Hard" (older AA variant): gpt-5.6-sol Max 65.9 (I), Medium 62.9 (I) [38].

## Table 2. Reasoning and knowledge

- **AA-GPQA** = GPQA Diamond run by AA. **Vals GPQA** = GPQA Diamond run by Vals AI (relayed).
- **AA-HLE** = Humanity's Last Exam run by AA (no tools).
- **ARC-AGI-2 / ARC-AGI-3** = ARC Prize verified results (relayed) unless marked V.
- **CritPt** = AA physics research-reasoning test.

| Model (effort) | AA-GPQA | Vals GPQA | GPQA vendor | AA-HLE | HLE vendor | ARC-AGI-2 | ARC-AGI-3 | CritPt |
|---|---|---|---|---|---|---|---|---|
| Claude Fable 5.1 (Max) | 93.7 (I) [32] | 93.4 (I) [31] | — | 59 (I) [3] | no tools 60.9; with tools 65.6 (V) [20][18] | 90 (V) [20] | — | 30 (I) [3] |
| Claude Opus 5.5 (Max) | — | — | — | 61 (I) [1] | no tools 64.4 (V) [19]; with tools 67.7 (V) [18] | 91.7 (I) [33] | — | 32 (I) [1] |
| Claude Sonnet 5.5 (Max) | — | — | — | 55 (I) [2] | no tools 56.9; with tools 64.5 (V) [21] | — | — | 31 (I) [2] |
| Claude Opus 4.6 (Non-reasoning High) | 84.0 (I) [32] | — | 91.3 (V) [26] | 19 (I) [7] | 53 (V, tool use not stated) [26] | — | — | 3 (I) [7] |
| Claude Sonnet 4.6 (Non-reasoning High) | 79.9 (I) [32] | 85.6 (I) [31] | 89.9 (V) [27] | 13 (I) [7] | 49 (V) [27] | Max: 58.3 (I) [33] | — | 1 (I) [7] |
| gpt-6-astra (Max) | 96.1 (I) [11]; xhigh 96.3 (I) [11] | — | 96.0 (V) [22] | 55 (I) [1] | with tools 57.2 (V) [18] | 95 (I) [33] | 62.7 (I) [33] | 32 (I) [1] |
| gpt-6.1-sol (Max) | — | — | — | 53 (I) [3] | — | 94.2 (I) [33] | 52.7 (I) [33] | 32 (I) [3] |
| gpt-6-sol (Max) | — | — | — | 48 (I) [4] | — | 89.6 (I) [33] | 4.6 (I) [33] | 31 (I) [4] |
| gpt-6-luna (Max) | — | — | — | 39 (I) [5] | — | 59.3 (I) [33] | 0.1 (I) [33] | 19 (I) [5] |
| gpt-5.6-sol (Max) | 94.1 (I) [32] | 95.2 (I) [31] | 94.6 (V) [23] | 49 (I) [5] | — | 92.5 (I) [33] | 7.8 (I) [33] | 32 (I) [5] |
| gpt-5.5 (xhigh) | 93.5 (I) [32] | 93.2 (I) [31] | 93.6 (V) [24] | 46 (I) [9] | no tools 41.4; with tools 52.2 (V) [24] | 85 (V) [24] | 0.4 (I) [33] | 27 (I) [9] |
| gpt-oss-120b (High) | 78.2 (I) [32] | — | 80.1 (V) [25] | 20 (I) [8] | 14.9 (V) [25] | — | — | 1 (I) [8] |
| grok-4.7 (xhigh) | — | — | — | 43 (I) [2] | — | — | — | 18 (I) [2] |
| grok-4.7-build-fast | — | — | — | — | — | — | — | — |
| grok-4.6 (High) | 94.9 (I) [32] | 94.7 (I) [31] | — | 43 (I) [6] | — | 67.1 (I) [33] | 2.1 (I) [33] | 17 (I) [6] |
| grok-4.5 (High) | 93.1 (I) [32] | 92.9 (I) [31] | — | 43 (I) [6] | — | 52.6 (I) [33] | 0.3 (I) [33] | 15 (I) [6] |
| gemini-3.8-flash (High) | 95.3 (I) [11] | 94.4 (I) [31] | — | 48 (I) [4] | HLE-Verified 54.9 (V) [30] | 89.2 (I) [33] | 10.4 (I) [33] | 18 (I) [4] |
| gemini-3.1-pro-preview | 94.1 (I) [32] | 95.5 (I) [31] | — | 47 (I) [8] | — | 77.1 (V) [40] | 0.4 (I) [33] | 18 (I) [8] |

## Table 3. Long context, instruction following, and work output

- **AA-LCR** = AA Long Context Reasoning v1.1.
- **MRCR v2** = OpenAI multi-round coreference test (vendor only; context band in cell).
- **AA-IFBench** = IFBench run by AA (relayed). AA no longer includes IFBench in the index, so current models have no value.
- **GDPval-AA** = AA's run of GDPval v2.1, an Elo rating on real professional work products (documents, analyses).
- **Briefcase** = AA-Briefcase v1.1, an Elo rating on knowledge-work tasks.
- **Omniscience** = AA-Omniscience index (knowledge accuracy minus hallucination penalty; range -100 to 100).

| Model (effort) | AA-LCR | MRCR v2 | AA-IFBench | GDPval-AA (Elo) | Briefcase (Elo) | Omniscience |
|---|---|---|---|---|---|---|
| Claude Fable 5.1 (Max) | 85 (I) [3] | — | — | 1756 (I) [3] | 1675 (I) [3] | 43 (I) [3] |
| Claude Opus 5.5 (Max) | 85 (I) [1] | — | — | 1866 (I) [1] | 1807 (I) [1] | 46 (I) [1] |
| Claude Sonnet 5.5 (Max) | 83 (I) [2] | — | — | 1838 (I) [2] | 1823 (I) [2] | 32 (I) [2] |
| Claude Opus 4.6 (Non-reasoning High) | 67 (I) [7] | — | 44.6 (I) [32] | — | — | 2 (I) [7] |
| Claude Sonnet 4.6 (Non-reasoning High) | 68 (I) [7] | — | 41.2 (I) [32] | — | — | -4 (I) [7] |
| gpt-6-astra (Max) | 81 (I) [1] | 256K-512K: 100.0; 512K-1M: 96.3 (V) [22] | — | 1572 (I) [1] | 1571 (I) [1] | 43 (I) [1] |
| gpt-6.1-sol (Max) | 83 (I) [3] | — | — | 1593 (I) [3] | 1561 (I) [3] | 42 (I) [3] |
| gpt-6-sol (Max) | 84 (I) [4] | — | — | 1508 (I) [4] | 1480 (I) [4] | 27 (I) [4] |
| gpt-6-luna (Max) | 83 (I) [5] | — | — | 1430 (I) [5] | 1336 (I) [5] | 1 (I) [5] |
| gpt-5.6-sol (Max) | 84 (I) [5] | — | 72.7 (I) [32] | 1609 (I) [5] | 1480 (I) [5] | 22 (I) [5] |
| gpt-5.5 (xhigh) | 84 (I) [9] | 64K-128K: 83.1; 128K-256K: 87.5 (V) [24] | 75.9 (I) [32] | 1350 (I) [9] | 1137 (I) [9] | 21 (I) [9] |
| gpt-oss-120b (High) | 52 (I) [8] | — | 69.0 (I) [32] | 608 (I) [8] | 0 (I) [8] | -49 (I) [8] |
| grok-4.7 (xhigh) | 77 (I) [2] | — | — | 1712 (I) [2] | 1644 (I) [2] | 32 (I) [2] |
| grok-4.7-build-fast | — | — | — | — | — | — |
| grok-4.6 (High) | 80 (I) [6] | — | — | 1619 (I) [6] | 1535 (I) [6] | 30 (I) [6] |
| grok-4.5 (High) | 79 (I) [6] | — | — | 1386 (I) [6] | 1281 (I) [6] | 25 (I) [6] |
| gemini-3.8-flash (High) | 81 (I) [4] | — | — | 1436 (I) [4] | 1203 (I) [4] | 30 (I) [4] |
| gemini-3.1-pro-preview | 82 (I) [8] | — | 77.1 (I) [32] | 791 (I) [8] | 456 (I) [8] | 32 (I) [8] |

## Table 4. Code review and bug finding

No code-review benchmark covers all models. Three tests come closest:
- **ReviewBench** (GitHub, 219 pull requests, judged by Claude Sonnet 5): grounded F1 of review comments. It lists only OpenAI models run through Codex, plus commercial review products whose models are not disclosed.
- **Bug Hunt Bench**: 105 bugs planted in two real repositories; the score counts planted bugs fixed (out of 105). Each model runs in its own agent CLI. The board warns that 3-run spreads reach 14 points, so the top rows cannot be ordered with confidence.
- **CWE-bench v1** (Collinear): security-weakness detection (relayed).

| Model | ReviewBench F1 | Bug Hunt Bench (fixes / 105) | CWE-bench v1 |
|---|---|---|---|
| Claude Fable 5.1 | — | Max: 43 (I, single run) [16] | 58.0 (I) [34] |
| Claude Opus 5.5 | — | Max: 41.7; xhigh: 36; high: 31.7 (I, mean of 3) [16] | 67.0 (I) [34] |
| Claude Sonnet 5.5 | — | Max: 51.3 (runs 57/54/43); xhigh: 36.0 (I) [16] | — |
| Claude Opus 4.6 | — | — | — |
| Claude Sonnet 4.6 | — | — | — |
| gpt-6-astra | — | Max: 45.0 (I, mean of 3); xhigh: 43 (I, single run) [16] | 68.0 (I) [34] |
| gpt-6.1-sol | — | Max: 44.3; xhigh: 42.7; high: 36.5 (I) [16] | — |
| gpt-6-sol | — | Max: 29.3; high: 20 (I) [16] | 52.0 (I) [34] |
| gpt-6-luna | — | 18.3 (I, effort not stated, relayed) [16] | — |
| gpt-5.6-sol | Max: 30.4; xhigh: 29.5; high: 26.8 (I) [17] | Max: 43.5 (mean of 2); xhigh: 39 (I) [16] | — |
| gpt-5.5 | xhigh: 18.8; high: 16.1 (I) [17] | — | — |
| gpt-oss-120b | — | — | — |
| grok-4.7 | — | 28.8 (I, effort not stated, relayed) [16] | 68.0 (I) [34] |
| grok-4.7-build-fast | — | — | — |
| grok-4.6 | — | 27.0 (I, effort not stated, relayed) [16] | 57.0 (I) [34] |
| grok-4.5 | — | — | — |
| gemini-3.8-flash | — | 18.0 (I, effort not stated, relayed) [16] | — |
| gemini-3.1-pro-preview | — | — | — |

ReviewBench context: the best entry overall is Copilot Code Review (Balanced) at F1 40.1. Codex with GPT-5.6 Sol (Max) ranks 4th of 28.

---

## Footnotes

All pages were retrieved on 2026-10-13. "Direct" means I read the page myself. "Relayed" means I read the number on the BenchLM page named in brackets (updated 2026-10-13).

1. AA comparison, Claude Opus 5.5 (Max, Default Fallback) vs GPT-6 Astra (Max). https://artificialanalysis.ai/models/comparisons/claude-opus-5-5-vs-gpt-6-astra — direct.
2. AA comparison, Claude Sonnet 5.5 (Max, Default Fallback) vs Grok 4.7 (xhigh). https://artificialanalysis.ai/models/comparisons/claude-sonnet-5-5-vs-grok-4-7 — direct.
3. AA comparison, Claude Fable 5.1 (Max, Default Fallback) vs GPT-6.1 Sol (Max). https://artificialanalysis.ai/models/comparisons/claude-fable-5-1-vs-gpt-6-1-sol — direct.
4. AA comparison, GPT-6 Sol (Max) vs Gemini 3.8 Flash (High). https://artificialanalysis.ai/models/comparisons/gpt-6-sol-vs-gemini-3-8-flash — direct.
5. AA comparison, GPT-6 Luna (Max) vs GPT-5.6 Sol (Max). https://artificialanalysis.ai/models/comparisons/gpt-6-luna-vs-gpt-5-6-sol — direct.
6. AA comparison, Grok 4.6 (High) vs Grok 4.5 (High). https://artificialanalysis.ai/models/comparisons/grok-4-6-vs-grok-4-5 — direct.
7. AA comparison, Claude Opus 4.6 vs Claude Sonnet 4.6 (both Non-reasoning, High; index marked estimated). https://artificialanalysis.ai/models/comparisons/claude-opus-4-6-vs-claude-sonnet-4-6 — direct.
8. AA comparison, Gemini 3.1 Pro Preview vs gpt-oss-120b (High). https://artificialanalysis.ai/models/comparisons/gemini-3-1-pro-preview-vs-gpt-oss-120b — direct.
9. AA comparison, GPT-5.5 (xhigh) vs GPT-6 Astra (Max). https://artificialanalysis.ai/models/comparisons/gpt-5-5-vs-gpt-6-astra — direct.
10. AA model leaderboard (Intelligence Index for every effort setting). https://artificialanalysis.ai/leaderboards/models — direct.
11. AA GPQA Diamond leaderboard. https://artificialanalysis.ai/evaluations/gpqa-diamond — direct.
12. AA Terminal-Bench 4.0 leaderboard (66 tasks, mini-swe-agent, pass@1 over 3 repeats). https://artificialanalysis.ai/evaluations/terminalbench-4-0 — direct.
13. Vals AI SWE-bench Verified leaderboard (archived benchmark, mainly mini-swe-agent; page updated 2026-09-01). https://www.vals.ai/benchmarks/swebench — direct.
14. Scale AI SWE-bench Pro public leaderboard (mini-swe-agent; no dates on page). https://labs.scale.com/leaderboard/swe_bench_pro_public — direct.
15. Cursor CursorBench 4.0 (set released 2026-09-10; page updated 2026-10-07). https://cursor.com/cursorbench — direct.
16. Bug Hunt Bench public data (run dates 2026-08-28 to 2026-09-30 for the rows with dates). https://bughunt.productcompass.pm/data/benchmark.json — direct for Claude and GPT rows; relayed for gpt-6-luna, grok-4.7, grok-4.6 and gemini-3.8-flash.
17. ReviewBench leaderboard data (snapshot dates 2026-06-29 to 2026-10-08). https://review-bench.ai/api/leaderboard — direct; per-row F1 from https://benchlm.ai/md/benchmarks/reviewbench.md.
18. VENDOR. Anthropic, "Claude Opus 5.5" announcement, 2026-09-22. https://www.anthropic.com/news/claude-opus-5-5 — direct. Opus 5.5 uses max effort, except Terminal-Bench 4.0 at xhigh. The table also gives Fable 5.1 (TB4.0 55.8, HLE with tools 65.6), GPT-6 Astra (TB4.0 57.9 at high, HLE with tools 57.2) and GPT-5.6 Sol (TB4.0 37.3), "as reported by OpenAI".
19. VENDOR. Anthropic, Claude Opus 5.5 System Card. https://www-cdn.anthropic.com/fc1b44717c85dc068bc6ba5024219938094694bd/Claude%20Opus%205.5%20System%20Card.pdf — relayed [benchlm.ai/md/models/claude-opus-5-5.md].
20. VENDOR. Anthropic, Claude Fable 5.1 and Mythos 5.1 System Card. https://www-cdn.anthropic.com/0339e6a7c5c7b87f5c07798616dc32c215d14235/Claude%20Fable%205.1%20&%20Claude%20Mythos%205.1%20System%20Card.pdf — relayed [benchlm.ai/md/models/claude-fable-5-1.md].
21. VENDOR. Anthropic, Claude Sonnet 5.5 announcement (https://www.anthropic.com/claude-sonnet-5-5) and system card (https://www-cdn.anthropic.com/870c8f525702625d2c62fc6dd04c857e3250bec1/Claude%20Sonnet%205.5%20System%20Card.pdf) — relayed [benchlm.ai/md/models/claude-sonnet-5-5.md].
22. VENDOR. OpenAI, GPT-6 Astra announcement (released 2026-09-03 per secondary coverage). https://openai.com/index/gpt-6-astra/ — relayed [benchlm.ai/md/models/gpt-6-astra.md].
23. VENDOR. OpenAI, GPT-5.6. https://openai.com/index/gpt-5-6/ — relayed [benchlm.ai/md/models/gpt-5-6-sol.md].
24. VENDOR. OpenAI, Introducing GPT-5.5. https://openai.com/index/introducing-gpt-5-5/ — relayed [benchlm.ai/md/models/gpt-5-5.md].
25. VENDOR. OpenAI, gpt-oss model card. https://cdn.openai.com/pdf/419b6906-9da6-406c-a19d-1bb078ac7637/oai_gpt-oss_model_card.pdf — relayed [benchlm.ai/md/models/gpt-oss-120b.md].
26. VENDOR. Anthropic, Claude Opus 4.6 system card. https://www-cdn.anthropic.com/14e4fb01875d2a69f646fa5e574dea2b1c0ff7b5.pdf — relayed [benchlm.ai/md/models/claude-opus-4-6.md].
27. VENDOR. Anthropic, Claude Sonnet 4.6 system card. https://www-cdn.anthropic.com/78073f739564e986ff3e28522761a7a0b4484f84.pdf — relayed [benchlm.ai/md/models/claude-sonnet-4-6.md].
28. VENDOR. xAI, Grok 4.7 launch post (launch 2026-09-21 per secondary coverage; one secondary table shows 37.6 for TB4.0 instead of 38.0). https://x.ai/news/grok-4-7 ; Grok 4.6 DeepSWE from https://x.ai/news/grok-4-6 — relayed [benchlm.ai/md/models/grok-4-7.md, grok-4-6.md].
29. VENDOR. xAI, Grok 4.5 launch post. https://x.ai/news/grok-4-5 — relayed [benchlm.ai/md/models/grok-4-5.md].
30. VENDOR. Google DeepMind, Gemini 3.8 Flash model card. https://deepmind.google/models/model-cards/gemini-3-8-flash/ — relayed [benchlm.ai/md/models/gemini-3-8-flash.md].
31. INDEPENDENT. Vals AI model pages (Terminal-Bench 2.1, LiveCodeBench, GPQA Diamond) — relayed. URLs: https://www.vals.ai/models/anthropic_claude-fable-5-1 · https://www.vals.ai/models/anthropic_claude-sonnet-4-6 · https://www.vals.ai/models/openai_gpt-6-astra · https://www.vals.ai/models/openai_gpt-5.6-sol · https://www.vals.ai/models/openai_gpt-5.5 · https://www.vals.ai/models/grok_grok-4.7 · https://www.vals.ai/models/grok_grok-4.6 · https://www.vals.ai/models/grok_grok-4.5 · https://www.vals.ai/models/google_gemini-3.8-flash · https://www.vals.ai/models/google_gemini-3.1-pro-preview
32. INDEPENDENT. AA model pages (Coding Index, GPQA Diamond, IFBench), effort not stated — relayed. URLs: https://artificialanalysis.ai/models/claude-fable-5-1 · /models/gpt-6-astra · /models/gpt-5-6-sol · /models/gpt-5-5 · /models/gpt-oss-120b · /models/claude-opus-4-6 · /models/claude-sonnet-4-6 · /models/grok-4-6 · /models/grok-4-5 · /models/gemini-3-8-flash · /models/gemini-3-1-pro-preview
33. INDEPENDENT. ARC Prize verified results — relayed. URLs: https://arcprize.org/results/anthropic-claude-opus-5-5 · /results/openai-gpt-6-astra · /results/openai-gpt-6-1-sol · /results/openai-gpt-6-sol (Max) · /results/openai-gpt-6-luna · /results/openai-gpt-5-6 · /results/xai-grok-4-6 · /results/xai-grok-4-5 · /results/google-gemini-3-8-flash · https://arcprize.org/leaderboard (Sonnet 4.6 Max, GPT-5.5, Grok 4.5 ARC-AGI-2/3, Gemini 3.1 Pro ARC-AGI-3)
34. INDEPENDENT. Collinear CWE-bench v1. https://cwe-bench.com/ — relayed.
35. INDEPENDENT. Proximal FrontierSWE v2. https://www.frontierswe.com/ — relayed.
36. VENDOR. OpenAI, Introducing GPT-6.1 Sol (https://openai.com/index/introducing-gpt-6-1-sol/) and Introducing GPT-6 Sol and Luna (https://openai.com/index/introducing-gpt-6-sol-and-luna/) — relayed.
37. INDEPENDENT. Terminal-Bench 2.0 official leaderboard. https://www.tbench.ai/leaderboard/terminal-bench/2.0 — relayed. (The live tbench.ai page now shows only Terminal-Bench 4.0, and its rows load dynamically, so I could not read them.)
38. INDEPENDENT. AA Terminal-Bench Hard. https://artificialanalysis.ai/evaluations/terminalbench-hard — direct.
39. INDEPENDENT. DeepSWE v1.1 leaderboard (Datacurve). https://deepswe.datacurve.ai/ — relayed.
40. VENDOR. Google, Gemini 3.1 Pro blog. https://blog.google/innovation-and-ai/models-and-research/gemini-models/gemini-3-1-pro/ — relayed.

---

## Ranking by domain

Each ranking uses groups, because small score gaps are inside the noise of most of these tests.

### Implementation (agentic coding)

Main evidence: AA Terminal-Bench 4.0 (one harness, one version, 15 of 18 models), CursorBench 4.0, AA Intelligence Index. Vendor SWE-bench Pro and Terminal-Bench numbers agree with the order.

1. **Top:** Claude Opus 5.5, Claude Sonnet 5.5, gpt-6-astra. AA TB4 60 / 64 / 59. Opus 5.5 and Sonnet 5.5 lead CursorBench 4.0 (57.8, 55.5). Astra is not on CursorBench.
2. **Strong:** gpt-6.1-sol (AA TB4 56), Claude Fable 5.1 (AA TB4 52, CursorBench 51.8, AA Coding Index 81.6, the highest relayed Coding Index).
3. **Mid:** gpt-6-sol (AA TB4 44), gpt-5.6-sol (40; CursorBench 41.7), grok-4.7 xhigh (26; CursorBench 46.3).
4. **Lower:** grok-4.6 (21), gemini-3.8-flash high (20), gpt-5.5 xhigh (15), gpt-6-luna (13), grok-4.5 (11).
5. **Weakest:** gemini-3.1-pro-preview (4), gpt-oss-120b (0; Scale SWE-bench Pro 16.2).

Not placeable on the same scale: Claude Opus 4.6 and Sonnet 4.6. Their only independent agentic coding numbers are older tests (Scale SWE-bench Pro: Opus 4.6 51.9, above Gemini 3.1 Pro 46.1; Vals SWE-bench Verified 78.2 / 77.4). They are roughly level with Gemini 3.1 Pro on those older tests. That suggests the lower groups, but it is an inference across benchmark generations.

**Evidence strength: strong** for the top three groups. Terminal-Bench 4.0 and CursorBench 4.0 are recent, independent and agree. **Weak** for grok-4.7-build-fast (no data) and the Antigravity Claude models.

### Code review

Main evidence: Bug Hunt Bench (finding and fixing hidden bugs), CWE-bench v1, ReviewBench (OpenAI models only). No benchmark covers code review across all vendors.

1. **Top cluster (cannot be ordered):** Claude Sonnet 5.5 (51.3), gpt-6-astra (45.0), gpt-6.1-sol (44.3), gpt-5.6-sol (43.5), Claude Fable 5.1 (43), Claude Opus 5.5 (41.7). All at Max effort. The board says spreads up to 14 points make this order unreliable. On CWE-bench, Astra (68), Opus 5.5 (67) lead Fable 5.1 (58).
2. **Mid:** gpt-6-sol (29.3; CWE 52), grok-4.7 (28.8; CWE 68), grok-4.6 (27.0; CWE 57).
3. **Lower:** gpt-6-luna (18.3), gemini-3.8-flash (18.0). On ReviewBench, gpt-5.5 xhigh (18.8) is well below gpt-5.6-sol Max (30.4).
4. **No code-review data:** Opus 4.6, Sonnet 4.6, gpt-oss-120b, grok-4.5, grok-4.7-build-fast, gemini-3.1-pro-preview. Use their implementation rank as a proxy.

Effort matters a lot here. Opus 5.5 drops from 41.7 (Max) to 31.7 (high). gpt-5.6-sol drops from 30.4 to 26.8 ReviewBench F1.

**Evidence strength: weak to moderate.** Bug Hunt Bench is small (105 bugs, 1–3 runs). ReviewBench excludes Claude, Grok and Gemini.

### Research-writing (research memos, long reasoning, writing)

Main evidence: AA Intelligence Index, AA-HLE, GDPval-AA and AA-Briefcase (Elo ratings on real professional documents), AA-LCR, AA-Omniscience. All from one independent source on one version.

1. **Top:** Claude Opus 5.5 (index 58, HLE 61, GDPval 1866, Briefcase 1807, LCR 85, Omniscience 46).
2. **Very strong:** Claude Sonnet 5.5 (56, GDPval 1838, Briefcase 1823), Claude Fable 5.1 (53, HLE 59, GDPval 1756, LCR 85, Omniscience 43).
3. **Strong:** gpt-6-astra (53, HLE 55, GDPval 1572, GPQA 96.1, ARC-AGI-2 95), gpt-6.1-sol (52, HLE 53, GDPval 1593).
4. **Mid:** grok-4.7 (46; GDPval 1712, which is high for its index), gpt-6-sol (48), gpt-5.6-sol (47), grok-4.6 (44).
5. **Lower:** gemini-3.8-flash high (41), grok-4.5 (39), gpt-5.5 xhigh (38), gpt-6-luna (38; Omniscience 1, which means many hallucinations).
6. **Weakest:** gemini-3.1-pro-preview (30; GDPval 791), Opus 4.6 and Sonnet 4.6 (26* and 25*, non-reasoning estimates only), gpt-oss-120b (12; Omniscience -49).

**Evidence strength: strong** for reasoning and knowledge-work output. **No direct writing-quality score** (for example, human preference for prose) was available, because the LMArena fetch failed.

### Ops-comms (short messages, instruction following)

Main evidence: weak. IFBench is the only instruction-following test, and AA measured it only for older models: gemini-3.1-pro-preview 77.1, gpt-5.5 75.9, gpt-5.6-sol 72.7, gpt-oss-120b 69.0, Opus 4.6 44.6 and Sonnet 4.6 41.2 (both non-reasoning). No current-generation model has an IFBench or IFEval score. AA-Omniscience (hallucination penalty) is a useful second signal for factual short messages.

Suggested reading of the evidence:
1. Any model in the top three research-writing groups can do this domain. The cost per AA index task differs a lot: gpt-6.1-sol Max $0.72, Opus 5.5 Max $5.98 (AA leaderboard [10]).
2. **Cheap and adequate:** gpt-5.6-sol and gpt-5.5 (good IFBench); gemini-3.8-flash (index 41, Omniscience 30).
3. **Avoid for facts:** gpt-6-luna (Omniscience 1) and gpt-oss-120b (Omniscience -49).

**Evidence strength: weak.** The router tier for this domain rests on proxies, not on a direct test.

---

## Gaps (little or no independent data)

- **grok-4.7-build-fast (Grok 4.7 Fast):** no benchmark at all, vendor or independent.
- **Claude Opus 4.6 and Sonnet 4.6 (Antigravity):** AA shows only "Non-reasoning, High" estimates. No Terminal-Bench 4.0, CursorBench 4.0, GDPval-AA or code-review data. The served variant through Antigravity is unknown.
- **gemini-3.8-flash medium and low:** only the AA index (40, 33) and CursorBench 4.0 medium (37.3). All other numbers are for high effort.
- **gpt-6.1-sol, gpt-6-sol, gpt-6-luna:** no SWE-bench (any), no CursorBench, no GPQA, no LiveCodeBench.
- **gpt-oss-120b:** only AA numbers, Vals SWE-bench Verified and Scale SWE-bench Pro. Nothing on current agentic tests except AA (where it scores 0 on Terminal-Bench 4.0).
- **Code review:** no benchmark covers all vendors. ReviewBench has no Claude, Grok or Gemini entries.
- **Instruction following:** no IFBench or IFEval for any current-generation model.
- **SWE-bench Verified:** archived; no independent score for any current-generation model.
- **Aider Polyglot:** no 2026 data found.
- **MRCR:** vendor numbers only (gpt-6-astra, gpt-5.5).
- **Relayed AA numbers** (Coding Index, GPQA, IFBench): BenchLM does not give the effort setting. A direct read of each AA model page would confirm it.

---

## Addendum: gpt-6.1-terra (collected 2026-11-10)

The 13.10.2026 tables above are unchanged. Artificial Analysis has since moved the Intelligence Index from v4.3.2 to v5.0.1, so a v5 index number is not comparable to the AA-II column in those tables. Terminal-Bench 4.0 and Bug Hunt Bench are the same tests as before. Cells below use the same "(I)" / "(V)" marks. An empty cell means I found no number. I did not guess.

PWC will launch this model at **high** effort, and gpt-6.1-sol at **medium**. The comparison that matches those settings is the one that matters for tiers. Max-effort numbers are included because Bug Hunt changes sharply with effort.

### Same-page comparison, the efforts PWC will launch

Direct read, 2026-11-10: [GPT-6.1 Terra (High) vs GPT-6.1 Sol (Medium)](https://artificialanalysis.ai/models/comparisons/gpt-6-1-terra-high-vs-gpt-6-1-sol-medium). Artificial Analysis Intelligence Index v5.0.1. Both columns are independent (I).

| | gpt-6.1-terra (high) | gpt-6.1-sol (medium) |
|---|---|---|
| Intelligence Index v5.0.1 | 42 | 46 |
| Terminal-Bench 4.0 | 41.9 | 48.0 |
| FrontierCode 2.0 | 37.5 | 33.4 |
| AA-Briefcase v1.1 (Elo) | 1264 | 1360 |
| AA-Omniscience v1.1 | 28 | 40 |
| HLE-Diamond | 35.4 | 46.0 |
| CritPt v2 hard subset | 61.5 | 67.0 |
| AutomationBench-AA | 58.5 | 62.6 |
| Terminal-Bench-Science 0.1 | 33.3 | 37.1 |
| Input / output USD per Mtok | 1.00 / 5.00 | 2.00 / 10.00 |
| Context | 1M | 1M |

Sol at medium leads on eight of the nine index parts. Terra at high leads on FrontierCode 2.0 only (37.5 vs 33.4).

### Other efforts, so the high-effort row is not mistaken for the ceiling

Direct reads, 2026-11-10, same index v5.0.1.

| Model (effort) | Index | TB4 | Briefcase | Omniscience | Source |
|---|---|---|---|---|---|
| gpt-6.1-terra (max) | 51 | 55.6 | 1403 | 30 | [Terra max vs Sol max](https://artificialanalysis.ai/models/comparisons/gpt-6-1-terra-vs-gpt-6-1-sol) (I) |
| gpt-6.1-sol (max) | 55 | 56.1 | 1555 | 42 | same page (I) |
| gpt-6.1-terra (medium) | 38 | 32.3 | 1190 | 27 | [Terra max vs Terra medium](https://artificialanalysis.ai/models/comparisons/gpt-6-1-terra-vs-gpt-6-1-terra-medium) (I) |
| gpt-6.1-terra (low) | 29 | — | — | — | [AA release page](https://artificialanalysis.ai/models/releases/gpt-6-1-terra) (I). TB4 for low was not on that page. |
| gpt-6.1-terra (xhigh) | 45 | — | — | — | same release page (I) |

The release page lists index only for low and xhigh. I did not fill the other cells from a different effort.

AA's 26.10.2026 article says the Coding Agent Index v2.0 is 48 for Terra and 54 for Sol, and does not name the effort on that 48. It says the xhigh and low settings sit on the cost frontier and the others sit behind it. [Article](https://artificialanalysis.ai/articles/gpt-6-1-terra-pushes-the-cost-efficiency-frontier) (I). Cache write on that page is $1.25 per million tokens (I). I did not put 48 into a table cell as if it were the high-effort score.

### Vendor

OpenAI, [Introducing GPT-6.1 Terra](https://openai.com/index/introducing-gpt-6-1-terra/), read 2026-11-10 (V):

- Terminal-Bench 4.0 at max effort: 50.3. GPT-5.6 Terra's published score on the same test: 21.5. OpenAI says Sol and Astra remain the better choice for the most complex coding tasks.
- API price: $1 input, $0.05 cached input, $5 output, per million tokens. The page does not state cache-write price or the context window.
- Internal error-rate benchmark at max effort: 4.3, "nearly matching" Astra and Sol. At low effort: 16.7, down from 53.6 for GPT-5.6 Terra. No independent copy of this test.
- Agents' Last Exam, MMMU-Pro, OSWorld 2.1: the page describes the direction (higher than GPT-5.6 Terra, on par with Astra at medium on Agents' Last Exam) and does not give the percentages. Those cells stay empty.

### Code review

Bug Hunt Bench public data, retrieved 2026-11-10 from https://bughunt.productcompass.pm/data/benchmark.json (I). The file's `meta.updated` is 2026-11-10. Scores are planted bugs fixed out of 105, Codex CLI, means of the non-superseded rows. The board's own note on Terra below max: the runs finished cleanly and the model stopped early (about 1.5k reasoning tokens at high, against about 36k at max).

| Model (effort) | Bug Hunt (fixes / 105) |
|---|---|
| gpt-6.1-terra (max) | 40.7 (mean of 3; runs 34, 42, 46; range 12) |
| gpt-6.1-terra (xhigh) | 11.3 (mean of 3) |
| gpt-6.1-terra (high) | 9.7 (mean of 3; runs 11, 8, 10) |
| gpt-6.1-terra (medium) | 7.3 (mean of 3) |
| gpt-6.1-terra (low) | 6.0 (mean of 3) |
| gpt-6.1-sol (medium) | 29.0 (mean of 2) |
| gpt-6.1-sol (high) | 36.5 (mean of 2) |
| gpt-6.1-sol (max) | 44.3 (mean of 3) |

No ReviewBench, CWE-bench, SWE-bench, CursorBench, or ARC-AGI number for gpt-6.1-terra turned up as a measured score. A BenchLM-style aggregator page listed many estimated scores; I did not use those.

### Where this sits, and the tiers I would set

Compared with gpt-6.1-sol at the effort each model will actually launch with.

- **Implementation.** Terra high is a step behind Sol medium on Terminal-Bench 4.0 (41.9 vs 48.0) and ahead on FrontierCode 2.0 (37.5 vs 33.4). Sol's current tier is 5. **Tier: 4.**
- **Code review.** At high, Bug Hunt is 9.7/105 against Sol medium's 29. The drop is not noise: the same model at max scores 40.7, close to Sol max at 44.3, and the bench says the high run stops early. Sol's current tier is 5. **Tier: 2.** Terra does not take review work while it launches at high.
- **Research-writing.** Index 42 vs 46, Briefcase 1264 vs 1360, HLE-Diamond 35.4 vs 46.0, Omniscience 28 vs 40. Sol's current tier is 4. **Tier: 3.**
- **Ops-comms.** No instruction-following score. Omniscience is the factual proxy and Terra is well behind (28 vs 40). Sol's current tier is 4. **Tier: 3.**

the user approved these four tiers on 10.11.2026. They are in the model-table overlay.

Both models sit on the ChatGPT plan, and the router picks the cheaper model that still clears the tier. Terra at $1/$5 against Sol at $2/$10 means a shared tier would send every qualifying task to Terra. The step down is what leaves the harder work on Sol.

---

## Addendum: Claude 5.6 / 5.2 / Haiku 5.5 (collected 2026-12-23)

The older tables stay unchanged. **Scales changed, so do not compare these cells with the older tables:**
- Artificial Analysis (AA) Intelligence Index is now **v5.1** (older: v4.3.2 and v5.0.1). It uses Terminal-Bench **4.1** and HLE-Diamond. [41]
- CursorBench is now **4.1** (older: 4.0). [45]
- CWE-bench is now **v2** (older: v1). [47]

All cells below that share a column are on one version. Marks are the same as above: (I) independent, (V) vendor, — means no number found. In the effort tables, every AA, CursorBench and Bug Hunt cell is (I).

Bug Hunt run counts: no mark = mean of 3 runs; † = mean of 2; ‡ = single run. [44] AA labels the Claude Opus, Sonnet and Fable rows "Default Fallback" (safeguard-blocked requests go to an earlier model). [41]

### Releases and API prices (USD per million tokens) (V) [49][50]

| Model | Released | Input | Output | Cache read | 5-minute cache write | Batch in / out | Context / max output |
|---|---|---|---|---|---|---|---|
| claude-opus-5-6 | 2026-12-21 | 4.00 | 20.00 | 0.20 | 5.00 | 2.00 / 10.00 | 1M / 128K |
| claude-sonnet-5-6 | 2026-12-21 | 2.00 | 10.00 | 0.10 | 2.50 | 1.00 / 5.00 | 1M / 128K |
| claude-fable-5-2 | 2026-11-09 | 8.00 | 40.00 | 0.20 | 10.00 | 4.00 / 20.00 | 1M / 128K |
| claude-haiku-5-5, prompt up to 100K | 2026-10-07 | 0.10 | 0.50 | 0.01 | 0.125 | 0.05 / 0.25 | 1M / 128K |
| claude-haiku-5-5, prompt over 100K | — | 0.50 | 2.50 | 0.05 | 0.625 | 0.25 / 1.25 | — |
| claude-opus-5-5 | — | 4.00 | 20.00 | 0.20 | 5.00 | 2.00 / 10.00 | — |
| claude-sonnet-5-5 | — | 2.00 | 10.00 | 0.10 | 2.50 | 1.00 / 5.00 | — |
| claude-fable-5-1 | — | 10.00 | 50.00 | 0.25 | 12.50 | 5.00 / 25.00 | — |
| gpt-6.1-sol (price as AA lists it) [42] | — | 2.00 | 10.00 | 0.10 | — | — | 1M / — |

Fast mode: Opus 5.6 $8 / $40, Fable 5.2 $16 / $80. [50]

### A. New models, every effort level

| Model | Effort | AA-II v5.1 | AA TB4.1 | Briefcase (Elo) | GDPval-AA (Elo) | Omniscience | USD / AA task | CursorBench 4.1 | Bug Hunt (/105) |
|---|---|---|---|---|---|---|---|---|---|
| claude-opus-5-6 | max | 65 | 73.2 | 1757 | 1769 | 69 | 11.56 | 63.9 | 64.3 |
| claude-opus-5-6 | xhigh | 62 | 68.7 | 1700 | 1720 | 67 | 3.48 | 60.9 | 58.0 |
| claude-opus-5-6 | high | 61 | 67.7 | 1677 | 1685 | 66 | 2.20 | 61.0 | 52.7 |
| claude-opus-5-6 | medium | 59 | 66.2 | 1646 | 1659 | 65 | 1.62 | 58.6 | 51.0 |
| claude-opus-5-6 | low | 59 | 64.6 | 1615 | 1658 | 65 | 1.44 | 58.9 | 51.3 |
| claude-sonnet-5-6 | max | 59 | 62.6 | 1731 | 1804 | 62 | 7.89 | 58.9 | 49.0 |
| claude-sonnet-5-6 | xhigh | 57 | 61.6 | 1665 | 1754 | 60 | 2.83 | 57.0 | 44.0 |
| claude-sonnet-5-6 | high | 54 | 57.1 | 1604 | 1712 | 59 | 1.42 | 53.7 | 43.7 |
| claude-sonnet-5-6 | medium | 49 | 52.0 | 1496 | 1612 | 57 | 0.74 | 51.1 | 37.3 |
| claude-sonnet-5-6 | low | 46 | 46.0 | 1427 | 1568 | 56 | 0.56 | 48.5 | 38.3 |
| claude-fable-5-2 | max | 62 | 61.6 | 1778 | 1833 | 67 | 32.63 | 61.3 | 58.0 |
| claude-fable-5-2 | xhigh | 59 | 61.6 | 1731 | 1762 | 65 | 18.26 | 58.8 | 49.0 |
| claude-fable-5-2 | high | 58 | 60.1 | 1672 | 1719 | 64 | 11.00 | 56.5 | 43.0† |
| claude-fable-5-2 | medium | 54 | 54.5 | 1615 | 1595 | 64 | 4.61 | 54.2 | 41.5† |
| claude-fable-5-2 | low | 51 | 54.5 | 1556 | 1550 | 63 | 3.74 | 53.4 | 41.0† |
| claude-haiku-5-5 | max | 34 | 33.3 | 1567 | 1632 | 12 | 2.28 | 48.4 | 21.5† |
| claude-haiku-5-5 | xhigh | 31 | 28.8 | 1516 | 1529 | 8 | 1.33 | 45.2 | 18.3 |
| claude-haiku-5-5 | high | 26 | 22.7 | 1434 | 1430 | 5 | 0.84 | 37.5 | 16.0† |
| claude-haiku-5-5 | medium | 22 | 15.2 | 1361 | 1288 | 4 | 0.46 | 34.2 | 12‡ |
| claude-haiku-5-5 | low | 17 | 12.6 | 1108 | 1136 | 2 | 0.18 | 27.8 | 11‡ |

### B. Comparison models, same sources and versions

| Model | Effort | AA-II v5.1 | AA TB4.1 | Briefcase (Elo) | GDPval-AA (Elo) | Omniscience | USD / AA task | CursorBench 4.1 | Bug Hunt (/105) |
|---|---|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | max | 55 | 59.1 | 1787 | 1866 | 48 | 12.22 | 58.1 | 41.7 |
| claude-opus-5-5 | xhigh | 54 | 59.6 | 1750 | 1848 | 43 | 7.40 | 56.7 | 36.0 |
| claude-opus-5-5 | high | 48 | 56.1 | 1673 | 1709 | 42 | 4.17 | 54.5 | 31.7 |
| claude-opus-5-5 | medium | 45 | 53.0 | 1609 | 1597 | 40 | 2.91 | 50.0 | 30.3 |
| claude-opus-5-5 | low | 32 | 31.3 | 1275 | 1243 | 39 | 1.16 | 42.7 | 22.3 |
| claude-sonnet-5-5 | max | 52 | 65.2 | 1804 | 1838 | 30 | 12.25 | 54.4 | 51.3 |
| claude-sonnet-5-5 | xhigh | 46 | 56.6 | 1729 | 1751 | 21 | 4.96 | 49.9 | 36.0 |
| claude-sonnet-5-5 | high | 38 | 43.9 | 1626 | 1554 | 19 | 1.98 | 43.8 | 34.3 |
| claude-sonnet-5-5 | medium | 28 | 30.3 | 1433 | 1331 | 19 | 0.94 | 34.3 | 23.3 |
| claude-sonnet-5-5 | low | 23 | 20.2 | 1268 | 1187 | 20 | 0.63 | 31.8 | 19.0 |
| claude-fable-5-1 | max | — | 53.5 | 1662 | 1774 | 46 | — | — | 43‡ |
| claude-fable-5-1 | xhigh | — | 55.6 | 1644 | 1743 | 44 | — | — | 29‡ |
| claude-fable-5-1 | high | — | 52.0 | 1572 | 1650 | 40 | — | — | 33‡ |
| claude-fable-5-1 | medium | — | 45.5 | 1519 | 1563 | 36 | — | — | 21‡ |
| claude-fable-5-1 | low | — | 40.4 | 1474 | 1477 | 34 | — | — | 29‡ |
| gpt-6.1-sol | max | — | 56.6 | 1555 | 1613 | 42 | — | 45.2 | 44.3 |
| gpt-6.1-sol | xhigh | — | 53.5 | 1504 | 1576 | 42 | — | 42.1 | 42.7 |
| gpt-6.1-sol | high | — | 51.0 | 1470 | 1533 | 41 | — | 41.6 | 36.5† |
| gpt-6.1-sol | medium | — | 48.0 | 1361 | 1467 | 40 | — | 41.4 | 29.0† |
| gpt-6.1-sol | low | — | 30.8 | 1114 | 1327 | 38 | — | 36.7 | 22.5† |

AA shows no v5.1 composite index or cost per task for claude-fable-5-1 and gpt-6.1-sol. Their single-test cells are on the same tests.

### C. Other independent tests

Effort is the highest or best one unless the cell says otherwise.

| Model | Vals Index [46] | Vals TB4.1 [46] | FrontierSWE v2 [48] | CWE-bench v2 pass@1 [47] | ARC-AGI-2 [51] | ARC-AGI-3 Standard [51] |
|---|---|---|---|---|---|---|
| claude-opus-5-6 | 70.03 (I) | 67.17 (I) | — | — | 95.4 (I) | xhigh 86.6 (I) |
| claude-sonnet-5-6 | 68.28 (I) | 62.63 (I) | — | — | high 92.1 (I)* | xhigh 70.7 (I)* |
| claude-fable-5-2 | 70.35 (I) | 66.16 (I) | 69.9 (I) | 75.0 (I) | xhigh 93.8 (I)* | xhigh 81.2 (I)* |
| claude-haiku-5-5 | 57.18 (I) | 35.86 (I) | 43.8 (I) | — | xhigh 61.3 (I) | max 0.5 (I) |
| claude-opus-5-5 | 68.60 (I) | 62.12 (I) | 62.3 (I) | 67.1 (I) | see older table | — |
| claude-sonnet-5-5 | 69.67 (I) | 63.64 (I) | 61.9 (I) | 61.4 (I) | — | — |
| claude-fable-5-1 | — | — | 56.5 (I) | — | — | — |
| gpt-6.1-sol | 62.55 (I) | 55.56 (I) | — | — | see older table | see older table |

\* ARC Prize says Anthropic released a Sonnet 5.6 checkpoint that differs from the tested one, and that Fable 5.2 medium and xhigh tuning changed after its test. [51]

Vals does not state the effort setting. Vals runs Terminal-Bench with mini-swe-agent.

### D. Long context and hallucination (AA, max effort) (I) [41][42]

| Model | AA-LCR | Omniscience hallucination rate (lower is better) |
|---|---|---|
| claude-opus-5-6 | — | 31.0% |
| claude-sonnet-5-6 | — | 34.6% |
| claude-fable-5-2 | 83 | 59.3% |
| claude-haiku-5-5 | 83 | 34.2% |
| claude-opus-5-5 | 85 | 50.3% |
| claude-sonnet-5-5 | 83 | 43.3% |
| claude-fable-5-1 | 85 | 70.0% |
| gpt-6.1-sol | 83 | 51.9% |

### E. Vendor numbers (V), max effort unless stated

From the Claude 5.6 system card [52]:

| Test | Opus 5.6 | Sonnet 5.6 | Opus 5.5 | Sonnet 5.5 | Fable 5.2 |
|---|---|---|---|---|---|
| Terminal-Bench 4.1 | 73.0 (V) | 67.9 (V) | 69.2 (V) | 68.8 (V) | 68.0 (V) |
| Terminal-Bench-Science 0.1 | 79.3 (V) | 74.9 (V) | 58.7 (V) | 59.9 (V) | 74.6 (V) |
| FrontierCode 2.0 Main (run by Cognition) | xhigh 57.6 (V) | xhigh 52.1 (V) | 47.3 (V) | 42.2 (V) | xhigh 50.2 (V) |
| HLE-Diamond, no tools | 78.5 (V) | 69.3 (V) | 66.5 (V) | 51.7 (V) | 79.3 (V) |
| Harvey LAB 2.0 (Elo) | 2219 (V) | 2109 (V) | 2031 (V) | 2029 (V) | 2132 (V) |
| AutomationBench 1.5 | 63 (V) | 50 (V) | 27 (V) | 35 (V) | 45 (V) |

Anthropic states that it retired SWE-bench and DeepSWE for the 5.6 card because of contamination and memorisation. [52]

SWE-bench and FrontierCode from earlier cards:

| Test | Fable 5.2 [53] | Fable 5.1 [53] | Opus 5.5 [53] | Sonnet 5.5 [54] | Haiku 5.5 [54] |
|---|---|---|---|---|---|
| SWE-bench Pro | 93.0 (V) | 81.2 (V) | 89.9 (V) | 81.3 (V) | 64.8 (V) |
| DeepSWE v1.1 | 74.3 (V) | — | — | — | — |
| Terminal-Bench 4.0 | — | — | — | 70.6 (V) [55] | 39.2 (V) [55] |
| FrontierCode 1.1 Main | — | — | — | 46.2; xhigh 52.1 (V) | 46.4 (V) |
| HLE no tools / with tools | 73.2 / 74.2 (V) | 60.9 / 65.6 (V) | 64.4 / 67.7 (V) | 56.9 / 64.5 (V) | 45.9 / 57.4 (V) |

### F. Code review (ReviewBench grounded F1) (I) [56]

ReviewBench has no entry for Opus 5.6, Sonnet 5.6, Fable 5.2, Haiku 5.5 or gpt-6.1-sol. Its Claude rows are for 5.5 and run in third-party review tools, so they are not comparable with the Codex rows in Table 4: Klaussy with Opus 5.5 67.4 (nits on), Laude RevEngine with Opus 5.5 59.6, Klaussy with Sonnet 5.5 44.1 (nits on) and 35.9 (default).

### Reading by domain

This is an inference from the tables, not a measured ranking.

- **Implementation.** Opus 5.6 leads (AA TB4.1 73.2, CursorBench 63.9, Vals TB4.1 67.2). Fable 5.2 and Sonnet 5.6 are close to each other (AA TB4.1 61.6 and 62.6; CursorBench 61.3 and 58.9; Vals TB4.1 66.2 and 62.6). Sonnet 5.5 max is above both on AA TB4.1 (65.2). Opus 5.6 at medium effort (TB4.1 66.2) is already above Opus 5.5 max (59.1) and Sonnet 5.5 max (65.2). Haiku 5.5 is far behind (33.3 at max).
- **Code review.** Bug Hunt: Opus 5.6 max 64.3, Fable 5.2 max 58, Sonnet 5.6 max 49. Opus 5.6 low (51.3) already matches Sonnet 5.5 max (51.3) and beats gpt-6.1-sol max (44.3). Haiku 5.5 is weak (21.5 at max).
- **Research-writing.** Opus 5.6 (index 65), Fable 5.2 (62), Sonnet 5.6 (59). Sonnet 5.6 has the highest GDPval-AA of the new models (1804). Fable 5.2 has the highest AA-Briefcase (1778) but a high hallucination rate (59%).
- **Ops-comms.** No instruction-following score exists. Haiku 5.5 is the cheapest, but its Omniscience index is low (2 to 12): it knows few facts. Its hallucination rate (34% at max) is close to Sonnet 5.6. Use it for short messages whose facts come from the prompt. Sonnet 5.6 low (Omniscience 56, $0.56 per AA task) is the safer choice when the model must recall facts.

### Claude Code auto permission mode

Haiku 5.5 supports auto mode. The docs list the supported models as "Claude Opus 4.6 or later, Sonnet 4.6 or later, Haiku 5.5, or a Fable model". On Bedrock, Google Cloud Agent Platform, Microsoft Foundry and Claude apps gateway sessions, Haiku 5.5 needs Claude Code v2.1.293 or later. An organisation can turn auto mode off. [57]

### Gaps

- No instruction-following score (IFBench: AA has no value for any model in these tables).
- No ReviewBench for the four new models. No CWE-bench for Opus 5.6, Sonnet 5.6 or Haiku 5.5. No FrontierSWE for the 5.6 models.
- No SWE-bench of any kind for the 5.6 models. I found no Claude 5.x row in the Scale SWE-bench Pro page HTML, which may load rows dynamically.
- Vals LiveCodeBench was last updated 2026-09-01 and has none of the four new models. [46]
- No AA-LCR for the 5.6 models. No AA-GPQA collected for any new model.
- No human-preference writing score (LMArena not retried).
- AA page "AutomationBench-AA" values (for example 91.8% for Opus 5.6) differ from the vendor AutomationBench 1.5 values (63%). The scoring may differ. I left the AA values out.

### Footnotes (addendum)

All retrieved 2026-12-23. All are direct reads unless marked relayed. Only the ReviewBench F1 values [56] are relayed.

41. INDEPENDENT. AA release comparisons (index v5.1, per effort). https://artificialanalysis.ai/models/comparisons/claude-opus-5-6-vs-claude-sonnet-5-6 · /claude-opus-5-6-vs-claude-fable-5-2 · /claude-sonnet-5-6-vs-claude-haiku-5-5
42. INDEPENDENT. AA model pages, including the data embedded in the page HTML (used for the comparison models and for hallucination rate and AA-LCR). https://artificialanalysis.ai/models/claude-opus-5-5 · /models/claude-sonnet-5-5 · /models/claude-fable-5-1 · /models/gpt-6-1-sol
43. INDEPENDENT. AA cost per task is the weighted cost per Intelligence Index task, from the pages in [41] and [42].
44. INDEPENDENT. Bug Hunt Bench public data (file updated 2026-12-22; non-superseded rows; Claude Code for Claude, Codex CLI for GPT). https://bughunt.productcompass.pm/data/benchmark.json
45. INDEPENDENT. CursorBench 4.1. https://cursor.com/cursorbench
46. INDEPENDENT. Vals AI Vals Index, Terminal-Bench 4.1 (both as of 2026-12-22) and LiveCodeBench. https://www.vals.ai/benchmarks/vals_index · /benchmarks/terminal-bench-4-1 · /benchmarks/lcb
47. INDEPENDENT. Collinear CWE-bench v2 (results as of 2026-12-16; 250 tasks). https://cwe-bench.com/
48. INDEPENDENT. Proximal FrontierSWE v2 (per-model mean reward, times 100). https://www.frontierswe.com/
49. VENDOR. Anthropic announcements. https://www.anthropic.com/claude-opus-5-6-and-sonnet-5-6 · https://www.anthropic.com/claude-fable-and-mythos-5-2 · https://www.anthropic.com/claude-haiku-5-5 ; context and max output from https://platform.claude.com/docs/en/about-claude/models/overview
50. VENDOR. Anthropic pricing. https://platform.claude.com/docs/en/about-claude/pricing
51. INDEPENDENT. ARC Prize verified results (semi-private). https://arcprize.org/results/anthropic-claude-opus-5-6 · /anthropic-claude-sonnet-5-6 · /anthropic-claude-fable-5-2 · /anthropic-claude-haiku-5-5
52. VENDOR. Claude Opus 5.6 and Sonnet 5.6 System Card, Table 8.1.A. https://www.anthropic.com/document/claude-opus-5-6-sonnet-5-6-system-card
53. VENDOR. Claude Fable 5.2 and Mythos 5.2 System Card, Table 8.1.A and sections 8.2 to 8.3. https://www.anthropic.com/document/claude-fable-5-2-mythos-5-2-system-card
54. VENDOR. Claude Haiku 5.5 System Card, Table 8.1.A. https://www.anthropic.com/claude-haiku-5-5-system-card
55. VENDOR. Claude Haiku 5.5 announcement. https://www.anthropic.com/claude-haiku-5-5
56. INDEPENDENT. ReviewBench (GitHub). https://review-bench.ai/api/leaderboard ; F1 table read from the BenchLM copy https://benchlm.ai/md/benchmarks/reviewbench.md (relayed).
57. VENDOR. Claude Code docs, permission modes. https://code.claude.com/docs/en/permission-modes

### Tiers (approved by the user 23.12.2026)

Order: code review / implementation / research-writing / ops-comms. Each tier stays the same as on the older version of the model.

| Row | Tiers | Routed by PWC |
|---|---|---|
| claude/opus (5.6) | 5/5/5/4 | yes |
| claude/fable (5.2) | 5/4/5/4 | yes |
| claude/sonnet (5.6) | 4/4/4/4 | yes |
| claude/haiku (5.5) | 2/2/2/3 | no. It is a subagent model only. |
