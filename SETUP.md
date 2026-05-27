# 🛒 Grocery Deal Tracker Bot — Setup Guide

Tracks your favorite items at **Walmart**, **Costco**, **Pavilions**, **Ralphs**, and **Smart & Final**.
Sends you a deal report every **Monday at 9 AM** via Telegram.

---

## Step 1 — Create Your Telegram Bot

1. Open Telegram and search for **@BotFather**
2. Send `/newbot`
3. Give it a name (e.g. *My Deal Bot*) and a username (e.g. `mydeals_bot`)
4. BotFather gives you a **token** — looks like: `7123456789:AAFxxx...`
   → **Save this, you'll need it**

---

## Step 2 — Get Your Chat ID

1. Search for **@userinfobot** on Telegram
2. Start it — it will reply with your **Chat ID** (a number like `123456789`)
   → **Save this too**

---

## Step 3 — Deploy to Railway (Free)

1. Go to [railway.app](https://railway.app) and sign up (free tier is enough)
2. Click **New Project → Deploy from GitHub repo**
3. Upload or push this folder to a GitHub repo first:
   ```
   git init
   git add .
   git commit -m "first commit"
   git remote add origin https://github.com/YOUR_USERNAME/deal-bot.git
   git push -u origin main
   ```
4. On Railway, connect your GitHub repo
5. Go to **Variables** tab and add:

| Variable | Value |
|---|---|
| `TELEGRAM_BOT_TOKEN` | your token from BotFather |
| `TELEGRAM_CHAT_ID` | your chat ID from @userinfobot |

6. Click **Deploy** — Railway installs dependencies and starts the bot automatically

---

## Step 4 — Add Your Grocery Items

Open your Telegram bot and use these commands:

```
/add walmart chicken breast
/add walmart greek yogurt
/add costco olive oil
/add costco salmon
/add pavilions organic eggs
/add ralphs sourdough bread
/add ralphs orange juice
/add smartandfinal rice 25lb
/add smartandfinal canned tomatoes
```

Then run `/list` to confirm your items, and `/check` to test it right now.

---

## Bot Commands

| Command | What it does |
|---|---|
| `/add <store> <item>` | Start tracking an item |
| `/remove` | Shows buttons to remove items |
| `/list` | Shows all tracked items |
| `/check` | Runs a deal check immediately |
| `/help` | Shows all commands |

**Store names:** `walmart` · `costco` · `pavilions` · `ralphs` · `smartandfinal`

---

## Schedule

The bot automatically checks every **Monday at 9:00 AM** and sends you a report.
You can also trigger it manually anytime with `/check`.

---

## Troubleshooting

- **Bot not responding?** Check Railway logs — usually a wrong token or chat ID
- **"No results found"?** Some items may not show up due to store website changes — try more specific names like `"chicken breast boneless"` instead of `"chicken"`
- **Railway sleeping?** Free tier stays active as long as the bot gets occasional messages — use `/check` weekly if needed
