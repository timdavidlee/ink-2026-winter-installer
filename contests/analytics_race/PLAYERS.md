# Analytics agent race: player guide

Build an AI agent that answers business questions about an online retailer's database. Your agent reads a question, writes SQL, runs it, and replies with the answer. Teams are ranked on how many answers are right, then on how little the agent spends and how fast it answers.

**This is a prototype:** the questions, the database, and the guides are ready. The date, the time limit, the models you may use, the budget, and how the final run calls your agent are set by the organizers.

## What you get

All in this folder, `contests/analytics_race/`:

| File | What it is |
|---|---|
| `PLAYERS.md` | This guide |
| [schema.md](schema.md) | The database guide: every table and column, the tricky columns, the business definitions (valid order, net sales, and others), and how to give answers |
| [handbook/](handbook/index.md) | The company handbook: 18 pages exported from Kestrel's staff intranet, written by different teams. Somewhere in it are the finance and support rules (fiscal years, tax, currency, marketing spend, support ticket codes). The expert questions need them, and several cannot be seen in the data. Start at [handbook/index.md](handbook/index.md) |
| [questions_for_players.json](questions_for_players.json) | Every question, with its answer format. No answers and no SQL |
| [build_db.py](build_db.py), [build_extras.py](build_extras.py) | Build the database on your computer |

You do not get the answers. The organizers grade your answers file against their key.

## Build the practice database

From the repository's folder:

```bash
uv run python -m contests.analytics_race.build_db --seed 1
```

- **Where it goes:** `contests/analytics_race/data/shop_seed1.sqlite`, one SQLite file of about 6 MB. It takes a few seconds, and git ignores the `data/` folder
- **What is in it:** Kestrel Outfitters, an online retailer: 19 tables, about 2,400 customers and 15,000 orders from 2025-01-01 to 2026-06-30
- **Seed 1 is practice data:** the final run uses another seed. Product, category, country, and other catalog names stay the same; customers, orders, and everything after them change. So an answer written into your agent by hand scores zero. Your agent must compute every answer from the data
- **Read-only:** your agent should only read the database. The final run opens it read-only

## The questions

`questions_for_players.json` has 219 questions, keyed by id. Each has a tier and one or two turns:

```json
"e001": {"tier": "easy", "turns": [
  {"question": "How many customers signed up during 2025 ...?", "answer_format": "integer", "tolerance": 0.01}
]}
```

| Tier | Ids | Questions | Answers | What it takes |
|---|---|---|---|---|
| Easy | e001 to e040 | 40 | 40 | One table or one simple join, one filter, one total |
| Medium | m001 to m040 | 40 | 40 | Two or three joins, grouping, date ranges, and the definitions in schema.md |
| Hard | h001 to h040 | 40 | 40 | Several steps: period-over-period change, cohorts, rankings, and the tricky columns in schema.md |
| Medium, two turns | m2s01 to m2s20 | 20 | 40 | A medium question, then a follow-up that uses its answer |
| Hard, two turns | h2s01 to h2s20 | 20 | 40 | The same, at hard level |
| Expert | x001 to x059 | 59 | 59 | Needs the rules in the handbook. Without them, the SQL runs and returns a wrong number that looks right |

That is 259 graded answers.

- **Two-turn questions are a conversation:** turn 2 says "that country" or "that product", meaning turn 1's answer. Your agent must keep turn 1 when it answers turn 2. Each turn is graded on its own
- **The handbook reads like a company intranet, not a rules list:** most pages have nothing to do with the questions, a rule may sit in the middle of an email thread or a contract, and some statements were later replaced. How your agent finds and uses the rules is part of the contest: put every page in the prompt, boil it down to a rules sheet beforehand, or look pages up as needed. Each choice trades accuracy against cost and speed
- **The guides decide the meaning:** when a question uses a term such as "valid orders", "net sales", "fiscal quarter", or "resolved ticket", schema.md or the handbook defines it. Answer by that definition, even where another reading seems natural

### Answer formats

| `answer_format` | Give | Example |
|---|---|---|
| `integer` | One whole number | `1148` |
| `number` | One number | `52340.17` |
| `text` | One string | `"Camping"` |
| `list` | A JSON array, in the order the question asks for | `["Camping", "Footwear", "Audio"]` |
| `set` | A JSON array, in any order | `["DE", "FR"]` |
| `table` | A JSON array of rows, each row an array of the columns in the order the question names | `[["FQ1", 812345.67], ["FQ2", 790001.12]]` |

- **Money:** US dollars, rounded to 2 decimals, unless the question asks for cents or a local currency
- **Percentages:** a number such as `12.34` for 12.34%, rounded to 2 decimals
- **The guides have the rest:** see "Answer conventions" at the end of schema.md, and what the handbook says about rounding and currency

## Your answers file

One JSON object, keyed by question id. A single-turn question maps to its answer. A two-turn question maps to a list of two answers, turn 1 first:

```json
{
  "e001": 1148,
  "m001": "United States",
  "m003": ["Camping", "Footwear", "Audio"],
  "m2s01": ["Tents", "Summit Tent Lite"],
  "x002": [["FQ1", 812345.67], ["FQ2", 790001.12], ["FQ3", 801234.5], ["FQ4", 950000.0]]
}
```

The values above show the shape only; they are not the answers.

- **Plain values:** write the answer itself, not `{"answer": ...}` or a sentence
- **A missing id is wrong:** it scores zero, like a wrong answer
- **Number text is fine:** `"$1,234.56"` and `"12.5%"` are read as numbers

## How answers are matched

- **Numbers:** right when within the question's `tolerance` of the key (0.01 unless the question says otherwise). An `integer` must match exactly
- **Text:** case and extra spaces do not matter; spelling does
- **Lists and tables:** the same length, and every item right, in order
- **Sets:** the same items, in any order
- **Two-turn questions:** each turn is right or wrong on its own. A wrong turn 1 usually makes turn 2 wrong too

## Ranking

- **Accuracy first:** the number of right answers on the final run
- **Then cost and speed:** among teams with the same accuracy, the cheaper agent ranks higher, then the faster one. How cost and time are measured is set by the organizers
- **Set by the organizers:** the date and time limit, which models you may use, the spending budget, and how the final run sends questions to your agent

## Where to start

1. Read [schema.md](schema.md), then the [handbook](handbook/index.md)
2. Build the practice database
3. Answer a few easy questions yourself in SQL, so you know the data
4. Build the smallest agent that works: a model, a tool that runs one SQL query, and a prompt
5. Run it on a mix of tiers, look at what it gets wrong, and improve it
