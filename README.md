# Cost Intelligence

[![tests](https://github.com/brunagur/cost-intelligence/actions/workflows/tests.yml/badge.svg)](https://github.com/brunagur/cost-intelligence/actions/workflows/tests.yml)

**Where a factory loses money, and what to do first.**

Five checks read a year of a plant's own tables and return one list of savings, largest first, with an owner and a first step for each. The checks do not care what the plant makes: the same code reviews a food plant, a pharmaceutical plant and a plastics plant. Code does every calculation. AI only writes prose, and code rejects any draft that contains a number not found in the results.

![Review screen](screenshots/review.png)

## The five checks

| Check | What it finds | Who acts |
|---|---|---|
| **1 · Cost vs standard** | Actual cost against the standard at the real volume, split into material price, yield, material usage, energy price, energy use, labour rate and labour hours, with the month the gap started | Production, Purchasing, Plant engineering |
| **2 · Purchases vs market** | A supplier charging more than the others for the same material in the same months; a price that did not follow its public index down (the World Bank commodity series), judged against last year's own price-to-index relation | Purchasing |
| **3 · Energy by hour** | Flexible loads (compressors, cold rooms, water treatment) running in peak-tariff hours; equipment that keeps drawing power with no production | Plant engineering |
| **4 · Hidden-loss products** | Products that look profitable when overhead is spread by volume and lose money once setups, quality tests and batches are charged to the products that cause them | Sales and pricing |
| **5 · Downtime and scrap** | The one cause that dominates a line's stops, read from the operators' free-text notes in English or Hebrew; months when scrap jumps far above the usual | Production |

**Every dollar is counted once.** A material price above standard and a purchase above the market are the same money, so when check 2 has a finding for a material, check 1's price findings are shown but not added. Scrap sits inside the material usage of check 1. Downtime is capacity, not cash. A price above a standard whose public index rose as much is a standard to update, not a saving. The headline total is what is left.

## How well it works

The checks were tested on **300 invented plants they had never seen** (100 per sector, seeds 5001 to 5100), each with ten problems planted in places and sizes drawn at random, after the rules were fixed.

| | Result |
|---|---|
| Planted problems found | **2,948 of 3,000 (98.3%)** |
| Findings on items with nothing planted | **2 in 300 plants** |
| Cost vs standard | 875 of 900 |
| Purchases vs market | 583 of 600 |
| Energy by hour | 600 of 600 |
| Hidden-loss products | 300 of 300 |
| Downtime and scrap | 590 of 600 |
| Note classifier (reason of a stop, 130,295 notes) | 94.5% right |

What it misses: a yield loss on a product too small for the money to clear the threshold, and a supplier who stopped following the index when the index barely moved. Invented plants are a fair test of the arithmetic, not a proof on real data. Numbers in `evaluation/test_summary.json`; rerun with `python evaluate.py`.

## Your own tables

Upload one workbook laid out like the template (one sheet per table: standards, production, purchases, materials, energy, machines, tariff, overhead, activity, log, lines), or several files, or a CSV. A sheet that is missing only switches off the checks that need it, and the review says which.

Real exports are rarely tidy, so the reader also copes with title rows above the header, blank rows and columns, sheet and column names written differently (`Vendor`, `Qty (kg)`, `Labor hours`, `ספק`, `חודש`), a sheet with the right columns under any name, numbers typed as text (`1,250.50`, `$1 250`, `12%`, `(300)`), months in any shape (`2025-03`, `03/2025`, `Mar 2025`, `March-25`, `202503`, a real date, an Excel serial), dates day-first or month-first decided from the data, yields given as `96` instead of `0.96`, yes/no as `y/n`, `true/false`, `1/0` or `כן/לא`, product names that differ between sheets only by case or spacing, and duplicate rows. Every repair is listed on the review page. The start page has a "Try a messy export" button that breaks the food example on purpose in five ways and reads it back; the tests check that each messy version gives the same findings as the clean one. Files are read in memory and never stored.

![Energy tab](screenshots/energy_tab.png)

## What AI does here, and how it is kept honest

- **The operators' notes** ("waiting for raw material", "המתנה לחומר גלם") are read by a keyword classifier in English and Hebrew, measured against the true reasons on the invented plants (94.5%).
- **The memo** can be drafted by a language model from a numbered list of facts taken from the findings. Code rejects the draft if any number in it is not in the facts or if any paragraph names no source; the memo assembled by code is shown instead. The visitor's own OpenAI key is used for one call and dropped.
- **Ask the review** is an agent with read-only tools (`findings`, `product`, `material`, `machine_group`, `line`) and three guardrails: a gate that answers off-topic or rule-changing questions with a fixed sentence, tools that return only what the checks computed, and a check that every number in the answer came from a tool result. The "Behind the scenes" box shows which tools it called.

![Ask screen](screenshots/ask.png)

## Run it

```bash
pip install -r requirements.txt
streamlit run streamlit_app.py
```

| File | Purpose |
|---|---|
| `checks.py` | The five checks, pure calculation, and the stale-standard rule |
| `ranking.py` | Which findings are added to the total and which are shown only, with the reason |
| `notes.py` | The keyword classifier for the operators' notes (English and Hebrew) |
| `reader.py` | Reads a visitor's workbook or CSV in any reasonable shape |
| `report.py`, `app_pages/` | The three screens and the charts |
| `exports.py` | The Excel export and the Word memo |
| `ai_memo.py` | The AI memo and the rules that check it |
| `agent.py` | The question-answering agent, its tools and guardrails |
| `make_data.py` | Builds the three example plants and the random test plants, with planted problems |
| `make_messy.py` | Breaks a clean example in five ways, for the reader's tests and the demo button |
| `evaluate.py` | The test on 300 unseen plants (`python evaluate.py`) |

## Data

The three companies (Demo Foods Ltd, Demo Pharma Ltd, Demo Plastics Ltd), their products, suppliers and every number in their tables are invented. The commodity indices are real: World Bank Commodity Price Data (the Pink Sheet), monthly, 2024 and 2025, in `data/market_indices.csv` with the source on every row. The electricity tariff is an illustrative time-of-use table (seasons × peak, shoulder, off-peak), not a utility's published rates.

## Tests

`pytest` runs the checks on the three examples (every planted problem must be found), the ranking rules, the note classifier, the agent's guardrails, the memo rules, the reader on five messy versions of the food plant plus month and number parsing, and the three screens end to end. GitHub Actions runs them on every push.
