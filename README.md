# Expense Tracker — Telegram bot + offline dashboard

Log spending by texting a Telegram bot in plain English. Everything is
stored in one local SQLite file. The dashboard is a single HTML file that
opens with a double-click — no server, no internet, no cloud, nothing paid.

```
you → Telegram bot → parser.py → db.py (expenses.db) → export.py (data.js) → dashboard.html
```

## Setup (5 steps)

**1. Get a bot token from BotFather**
Open Telegram, message [@BotFather](https://t.me/BotFather), send `/newbot`,
and follow the prompts. It'll give you a token that looks like
`123456789:AAExxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx`.

**2. Fill in `config.json`**
Copy the template and fill in your own values — `config.json` is gitignored
so your token never gets committed:

```bash
cp config.example.json config.json
```

Then open `config.json` and paste your token, plus set your currency and budgets:

```json
{
  "telegram_token": "123456789:AAExxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
  "currency": "₹",
  "monthlyBudget": 40000,
  "budgets": { "travel": 3000, "food": 6000, "...": "..." }
}
```

**3. Install the one dependency**

```bash
pip install python-telegram-bot
```

**4. Run the bot**

```bash
python bot.py
```

Leave this running (on your laptop, a Raspberry Pi, whatever you like — it
never talks to anything but Telegram's servers and your local disk). Message
your bot on Telegram to start logging.

**5. Open the dashboard**
Double-click `dashboard.html`. It reads `data.js`, which the bot regenerates
after every message, so refreshing the page (or reopening it) always shows
your latest numbers. Before you've sent your first message, it shows sample
data so you can see what it looks like.

## Example messages

```
spent 500 on ola
swiggy 420 dinner
1.5k myntra shirt
2l invested in fd
blinkit 800 groceries
netflix 199
rs 200 chai
₹1,250 for electricity bill
sip 5000
got salary 75000
received cashback 150
```

The bot figures out the amount (handles `500`, `1,250`, `1.5k` = 1500,
`2l` = 200000, `rs 500`, `₹500`, `500rs`), guesses a category from keywords,
detects income vs. expense, and stores the rest of the message as a note.

## Bot commands

| Command    | What it does                                   |
|------------|-------------------------------------------------|
| `/start`   | Welcome message + quick examples                 |
| `/help`    | Full guide to logging and commands               |
| `/total`   | This month's spend vs. budget, with a burn bar   |
| `/budget`  | Every category's cap and how much you've used    |
| `/undo`    | Deletes the last entry *you* logged              |

## Editing categories or keywords

Open `parser.py` and edit the `CATEGORIES` dict near the top — it's just
`{"category": ["keyword", "keyword", ...]}`. Add a merchant name, a slang
term, whatever you actually type. Same file has `INCOME_KEYWORDS` (words
that flag a message as income) and `FILLER_WORDS` (words stripped out of
the note).

## Files

| File             | Purpose                                                        |
|------------------|-----------------------------------------------------------------|
| `parser.py`      | Turns a message into `{amount, category, note, type}`            |
| `db.py`          | SQLite storage (`expenses.db`), one `txns` table                |
| `export.py`      | Dumps the DB + `config.json` into `data.js` for the dashboard    |
| `bot.py`         | The Telegram bot itself                                          |
| `config.json`    | Your bot token, currency, and budget caps                       |
| `dashboard.html` | The offline dashboard (reads `data.js` via a `<script>` tag)     |
| `expenses.db`    | Created automatically on first run — your actual data           |
| `data.js`        | Auto-regenerated after every message — never edit by hand        |

## Privacy

`expenses.db` and `data.js` never leave your machine. The bot only talks to
Telegram's API to receive your messages and send replies — nothing is
uploaded anywhere else. `config.json`'s bot token is deliberately excluded
from `data.js`, so the browser-facing file never contains a secret.
