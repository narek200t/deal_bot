import os
import json
import asyncio
import logging
import httpx
from datetime import datetime
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes
from bs4 import BeautifulSoup

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
ITEMS_FILE = "items.json"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

# ── Item storage ──────────────────────────────────────────────────────────────

def load_items() -> dict:
    if os.path.exists(ITEMS_FILE):
        with open(ITEMS_FILE) as f:
            return json.load(f)
    return {"walmart": [], "costco": [], "pavilions": [], "ralphs": [], "smartandfinal": []}

def save_items(data: dict):
    with open(ITEMS_FILE, "w") as f:
        json.dump(data, f, indent=2)

# ── Scrapers ──────────────────────────────────────────────────────────────────

async def search_walmart(item: str, client: httpx.AsyncClient) -> dict | None:
    url = f"https://www.walmart.com/search?q={item.replace(' ', '+')}"
    try:
        r = await client.get(url, headers=HEADERS, timeout=15, follow_redirects=True)
        soup = BeautifulSoup(r.text, "html.parser")

        # Try to find price and product name from meta / structured data
        script_tags = soup.find_all("script", type="application/ld+json")
        for tag in script_tags:
            try:
                data = json.loads(tag.string)
                if isinstance(data, list):
                    data = data[0]
                if data.get("@type") in ("Product", "ItemList"):
                    offers = data.get("offers", {})
                    if isinstance(offers, list):
                        offers = offers[0]
                    price = offers.get("price") or offers.get("lowPrice")
                    name = data.get("name", item)
                    product_url = data.get("url", url)
                    if price:
                        return {"store": "Walmart 🛒", "name": name, "price": f"${price}", "url": product_url}
            except Exception:
                continue

        # Fallback: look for price in page text patterns
        price_tag = soup.find("span", {"itemprop": "price"})
        name_tag = soup.find("span", {"itemprop": "name"})
        if price_tag and name_tag:
            return {
                "store": "Walmart 🛒",
                "name": name_tag.get_text(strip=True),
                "price": price_tag.get_text(strip=True),
                "url": url,
            }
    except Exception as e:
        logger.warning(f"Walmart scrape failed for '{item}': {e}")
    return None


async def search_costco(item: str, client: httpx.AsyncClient) -> dict | None:
    url = f"https://www.costco.com/CatalogSearch?dept=All&keyword={item.replace(' ', '+')}"
    try:
        r = await client.get(url, headers=HEADERS, timeout=15, follow_redirects=True)
        soup = BeautifulSoup(r.text, "html.parser")

        product = soup.find("div", class_="product-tile-set")
        if not product:
            product = soup.find("div", {"data-testid": "product-tile"})
        if not product:
            product = soup.find("li", class_="product")

        if product:
            name_el = product.find("span", class_="description") or product.find("a", class_="product-title")
            price_el = product.find("div", class_="price") or product.find("span", class_="value")
            link_el = product.find("a", href=True)
            name = name_el.get_text(strip=True) if name_el else item
            price = price_el.get_text(strip=True) if price_el else "See site"
            link = "https://www.costco.com" + link_el["href"] if link_el and link_el["href"].startswith("/") else url
            return {"store": "Costco 🏪", "name": name, "price": price, "url": link}
    except Exception as e:
        logger.warning(f"Costco scrape failed for '{item}': {e}")
    return None


async def search_pavilions(item: str, client: httpx.AsyncClient) -> dict | None:
    url = f"https://www.pavilions.com/shop/search-results.html?q={item.replace(' ', '%20')}"
    try:
        r = await client.get(url, headers=HEADERS, timeout=15, follow_redirects=True)
        soup = BeautifulSoup(r.text, "html.parser")

        product = soup.find("div", class_="product-title") or soup.find("span", class_="product-title")
        price = soup.find("span", class_="price-per") or soup.find("em", class_="price")
        name = product.get_text(strip=True) if product else item
        price_text = price.get_text(strip=True) if price else "See site"
        return {"store": "Pavilions 🌿", "name": name, "price": price_text, "url": url}
    except Exception as e:
        logger.warning(f"Pavilions scrape failed for '{item}': {e}")
    return None


async def search_ralphs(item: str, client: httpx.AsyncClient) -> dict | None:
    url = f"https://www.ralphs.com/search?query={item.replace(' ', '%20')}&searchType=natural"
    try:
        r = await client.get(url, headers=HEADERS, timeout=15, follow_redirects=True)
        soup = BeautifulSoup(r.text, "html.parser")

        # Ralphs (Kroger platform) embeds product data in a __NEXT_DATA__ script
        next_data = soup.find("script", id="__NEXT_DATA__")
        if next_data:
            try:
                data = json.loads(next_data.string)
                products = (
                    data.get("props", {})
                    .get("pageProps", {})
                    .get("initialData", {})
                    .get("searchResult", {})
                    .get("products", [])
                )
                if products:
                    p = products[0]
                    name = p.get("description", item)
                    price = p.get("price", {}).get("regularPrice") or p.get("price", {}).get("pricePerUnit")
                    price_str = f"${price}" if price else "See site"
                    slug = p.get("vanityUrl") or ""
                    link = f"https://www.ralphs.com/p/{slug}" if slug else url
                    return {"store": "Ralphs 🔴", "name": name, "price": price_str, "url": link}
            except Exception:
                pass

        # Fallback: look for structured product elements
        product = soup.find("div", {"data-testid": "product-card"}) or soup.find("article", class_="ProductCard")
        if product:
            name_el = product.find("span", {"data-testid": "product-title"}) or product.find("p", class_="kds-Text")
            price_el = product.find("mark", {"data-testid": "cart-page-item-unit-price"}) or product.find("span", class_="kds-Price")
            name = name_el.get_text(strip=True) if name_el else item
            price = price_el.get_text(strip=True) if price_el else "See site"
            return {"store": "Ralphs 🔴", "name": name, "price": price, "url": url}
    except Exception as e:
        logger.warning(f"Ralphs scrape failed for '{item}': {e}")
    return None


async def search_smartandfinal(item: str, client: httpx.AsyncClient) -> dict | None:
    url = f"https://www.smartandfinal.com/search?q={item.replace(' ', '+')}"
    try:
        r = await client.get(url, headers=HEADERS, timeout=15, follow_redirects=True)
        soup = BeautifulSoup(r.text, "html.parser")

        # Try JSON-LD structured data first
        script_tags = soup.find_all("script", type="application/ld+json")
        for tag in script_tags:
            try:
                data = json.loads(tag.string)
                if isinstance(data, list):
                    data = data[0]
                if data.get("@type") == "Product":
                    offers = data.get("offers", {})
                    if isinstance(offers, list):
                        offers = offers[0]
                    price = offers.get("price")
                    name = data.get("name", item)
                    link = data.get("url", url)
                    if price:
                        return {"store": "Smart & Final 🟡", "name": name, "price": f"${price}", "url": link}
            except Exception:
                continue

        # Fallback: generic product card selectors
        product = (
            soup.find("div", class_="product-item")
            or soup.find("div", class_="product-tile")
            or soup.find("li", class_="product-item")
        )
        if product:
            name_el = product.find("a", class_="product-item-link") or product.find("span", class_="product-name")
            price_el = product.find("span", class_="price") or product.find("span", class_="product-price")
            link_el = product.find("a", href=True)
            name = name_el.get_text(strip=True) if name_el else item
            price = price_el.get_text(strip=True) if price_el else "See site"
            link = link_el["href"] if link_el else url
            if not link.startswith("http"):
                link = "https://www.smartandfinal.com" + link
            return {"store": "Smart & Final 🟡", "name": name, "price": price, "url": link}
    except Exception as e:
        logger.warning(f"Smart & Final scrape failed for '{item}': {e}")
    return None


async def scrape_all(items: dict) -> list[dict]:
    results = []
    async with httpx.AsyncClient() as client:
        all_stores = ["walmart", "costco", "pavilions", "ralphs", "smartandfinal"]
        scraper_map = {
            "walmart": search_walmart,
            "costco": search_costco,
            "pavilions": search_pavilions,
            "ralphs": search_ralphs,
            "smartandfinal": search_smartandfinal,
        }

        tasks = []
        for store in all_stores:
            for item in items.get(store, []):
                tasks.append(scraper_map[store](item, client))

        responses = await asyncio.gather(*tasks)
        results = [r for r in responses if r]
    return results

# ── Telegram message builder ───────────────────────────────────────────────────

def build_message(results: list[dict]) -> str:
    if not results:
        return "🔍 No results found this week. Try adding more items with /add"

    lines = ["🛍️ *Your Weekly Deals Report*\n"]
    by_store: dict[str, list] = {}
    for r in results:
        by_store.setdefault(r["store"], []).append(r)

    for store, items in by_store.items():
        lines.append(f"*{store}*")
        for it in items:
            lines.append(f"• {it['name']}\n  💰 {it['price']} — [View]({it['url']})")
        lines.append("")

    lines.append(f"_Updated: {datetime.now().strftime('%b %d, %Y')}_")
    return "\n".join(lines)

# ── Scheduled job ─────────────────────────────────────────────────────────────

async def weekly_check(app: Application):
    logger.info("Running weekly deal check...")
    items = load_items()
    total = sum(len(v) for v in items.values())
    if total == 0:
        await app.bot.send_message(chat_id=CHAT_ID, text="⚠️ No items configured yet. Use /add to add grocery items.")
        return

    results = await scrape_all(items)
    msg = build_message(results)
    await app.bot.send_message(chat_id=CHAT_ID, text=msg, parse_mode="Markdown", disable_web_page_preview=True)

# ── Command handlers ──────────────────────────────────────────────────────────

async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = (
        "👋 *Welcome to your Deal Tracker Bot!*\n\n"
        "I check Walmart, Costco, Pavilions, Ralphs & Smart & Final weekly and send you the best prices on your grocery items.\n\n"
        "*Commands:*\n"
        "/add — Add an item to track\n"
        "/remove — Remove a tracked item\n"
        "/list — See all tracked items\n"
        "/check — Run a check right now\n"
        "/help — Show this message"
    )
    await update.message.reply_text(text, parse_mode="Markdown")


async def add_item(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not ctx.args:
        await update.message.reply_text(
            "Usage: `/add <store> <item name>`\n\n"
            "Stores: `walmart`, `costco`, `pavilions`, `ralphs`, `smartandfinal`\n\n"
            "Example: `/add ralphs chicken breast`",
            parse_mode="Markdown",
        )
        return

    store = ctx.args[0].lower()
    if store not in ("walmart", "costco", "pavilions", "ralphs", "smartandfinal"):
        await update.message.reply_text("❌ Store must be: `walmart`, `costco`, `pavilions`, `ralphs`, or `smartandfinal`", parse_mode="Markdown")
        return

    item = " ".join(ctx.args[1:]).strip()
    if not item:
        await update.message.reply_text("❌ Please include an item name after the store.")
        return

    data = load_items()
    if item.lower() not in [i.lower() for i in data[store]]:
        data[store].append(item)
        save_items(data)
        await update.message.reply_text(f"✅ Added *{item}* to {store.capitalize()} tracking!", parse_mode="Markdown")
    else:
        await update.message.reply_text(f"ℹ️ *{item}* is already being tracked at {store.capitalize()}.", parse_mode="Markdown")


async def list_items(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    data = load_items()
    lines = ["📋 *Your Tracked Items:*\n"]
    has_any = False
    for store, items in data.items():
        if items:
            has_any = True
            lines.append(f"*{store.capitalize()}*")
            for it in items:
                lines.append(f"  • {it}")
            lines.append("")
    if not has_any:
        await update.message.reply_text("You have no items yet. Use /add to start tracking!", parse_mode="Markdown")
    else:
        await update.message.reply_text("\n".join(lines), parse_mode="Markdown")


async def remove_item(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    data = load_items()
    all_items = [(store, item) for store, items in data.items() for item in items]

    if not all_items:
        await update.message.reply_text("No items to remove. Use /add first.")
        return

    keyboard = [
        [InlineKeyboardButton(f"❌ {item} ({store})", callback_data=f"remove|{store}|{item}")]
        for store, item in all_items
    ]
    await update.message.reply_text("Select an item to remove:", reply_markup=InlineKeyboardMarkup(keyboard))


async def remove_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    _, store, item = query.data.split("|", 2)
    data = load_items()
    if item in data.get(store, []):
        data[store].remove(item)
        save_items(data)
        await query.edit_message_text(f"✅ Removed *{item}* from {store.capitalize()}.", parse_mode="Markdown")
    else:
        await query.edit_message_text("Item not found.")


async def manual_check(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🔍 Checking deals now, please wait...")
    items = load_items()
    total = sum(len(v) for v in items.values())
    if total == 0:
        await update.message.reply_text("No items configured. Use /add to add some!")
        return
    results = await scrape_all(items)
    msg = build_message(results)
    await update.message.reply_text(msg, parse_mode="Markdown", disable_web_page_preview=True)


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", start))
    app.add_handler(CommandHandler("add", add_item))
    app.add_handler(CommandHandler("list", list_items))
    app.add_handler(CommandHandler("remove", remove_item))
    app.add_handler(CommandHandler("check", manual_check))
    app.add_handler(CallbackQueryHandler(remove_callback, pattern=r"^remove\|"))

    scheduler = AsyncIOScheduler()
    # Every Monday at 9:00 AM
    scheduler.add_job(weekly_check, "cron", day_of_week="mon", hour=9, minute=0, args=[app])
    scheduler.start()

    logger.info("Bot is running...")
    app.run_polling()


if __name__ == "__main__":
    main()
