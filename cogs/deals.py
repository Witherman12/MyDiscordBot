import asyncio
import datetime
import os
import re
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

import aiohttp
import certifi
import discord
import pymongo
from bs4 import BeautifulSoup
from discord import app_commands
from discord.ext import commands, tasks

MONGO_URI = os.environ.get("MONGODB_URI")
client = pymongo.MongoClient(MONGO_URI, tlsCAFile=certifi.where(), tlsAllowInvalidCertificates=True)
db = client["GloriousDatabase"]
deals_col = db["Deals"]

TZ_GREECE = ZoneInfo("Europe/Athens")
# Έλεγχος 4 φορές την ημέρα (09:15, 13:15, 17:15, 21:15) για ευγενικό scraping
DEAL_CHECK_TIMES = [
    datetime.time(hour=h, minute=15, tzinfo=TZ_GREECE) for h in (9, 13, 17, 21)
]

PRICE_RE = re.compile(r"(\d+(?:[.,]\d{1,2})?)")

WARHAMMER_KEYWORDS = (
    "warhammer", "40k", "40,000", "40000", "kill team", "age of sigmar",
    "aos", "horus heresy", "old world", "citadel", "combat patrol",
    "space marine", "tyranid", "necron", "ork", "chaos", "aeldari",
    "drukhari", "astra militarum", "adepta sororitas", "custodes",
    "mechanicus", "tau", "votann", "black templars", "blood angels",
    "dark angels", "death guard", "thousand sons", "world eaters",
    "emperor's children", "grey knights", "genestealer", "imperial knights",
)


def parse_price(text: str | None) -> float | None:
    if not text:
        return None
    cleaned = text.replace("\xa0", " ").replace("€", "").strip()
    match = PRICE_RE.search(cleaned)
    if not match:
        return None
    return float(match.group(1).replace(",", "."))


def is_warhammer_item(title: str, url: str = "") -> bool:
    haystack = f"{title} {url}".lower()
    return any(kw in haystack for kw in WARHAMMER_KEYWORDS)


class DealsTracker(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.deals_channel_id = 850011185314267177
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
            ),
            "Accept-Language": "el-GR,el;q=0.9,en;q=0.8",
        }

    async def cog_load(self):
        self.check_deals_task.start()

    def cog_unload(self):
        self.check_deals_task.cancel()

    # ----------------------------------------------------
    # 1. MONOKEROS STORE (WooCommerce Store API + HTML Fallback)
    # ----------------------------------------------------
    async def fetch_monokeros(self, session: aiohttp.ClientSession, min_discount: int = 10) -> list[dict]:
        deals = []
        api_url = "https://www.monokeros-store.gr/wp-json/wc/store/v1/products?on_sale=true&per_page=100"
        try:
            async with session.get(api_url, headers=self.headers, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                if resp.status == 200:
                    products = await resp.json()
                    for item in products:
                        name = item.get("name", "")
                        link = item.get("permalink", "")
                        cats = " ".join(c.get("name", "") for c in item.get("categories", []))
                        if not is_warhammer_item(f"{name} {cats}", link):
                            continue

                        prices = item.get("prices", {})
                        minor = int(prices.get("currency_minor_unit", 2))
                        div = 10**minor
                        regular = float(prices.get("regular_price", 0)) / div
                        sale = float(prices.get("sale_price", 0)) / div
                        if regular <= 0 or sale <= 0 or sale >= regular:
                            continue

                        discount = round((1 - sale / regular) * 100)
                        if discount < min_discount:
                            continue

                        images = item.get("images") or []
                        deals.append({
                            "store": "Monokeros Store",
                            "title": name,
                            "url": link,
                            "old_price": regular,
                            "new_price": sale,
                            "discount": discount,
                            "image": images[0].get("src") if images else None,
                            "color": discord.Color.purple(),
                        })
                    return deals
        except Exception as e:
            print(f"[Deals] Monokeros API fallback λόγω: {e}")

        # HTML Fallback αν το Store API είναι απενεργοποιημένο
        url = "https://www.monokeros-store.gr/product-category/warhammer/"
        try:
            async with session.get(url, headers=self.headers, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                if resp.status != 200:
                    return deals
                soup = BeautifulSoup(await resp.text(), "html.parser")
                for card in soup.select("li.product"):
                    del_el = card.select_one("del .amount, del")
                    ins_el = card.select_one("ins .amount, ins")
                    link_el = card.select_one("a.woocommerce-LoopProduct-link, a[href]")
                    title_el = card.select_one(".woocommerce-loop-product__title, h2, h3")
                    if not (del_el and ins_el and link_el and title_el):
                        continue
                    old_p = parse_price(del_el.get_text())
                    new_p = parse_price(ins_el.get_text())
                    if not old_p or not new_p or new_p >= old_p:
                        continue
                    discount = round((1 - new_p / old_p) * 100)
                    if discount < min_discount:
                        continue
                    img_el = card.select_one("img")
                    deals.append({
                        "store": "Monokeros Store",
                        "title": title_el.get_text(strip=True),
                        "url": link_el["href"],
                        "old_price": old_p,
                        "new_price": new_p,
                        "discount": discount,
                        "image": img_el.get("src") if img_el else None,
                        "color": discord.Color.purple(),
                    })
        except Exception as e:
            print(f"[Deals] Monokeros HTML error: {e}")
        return deals

    # ----------------------------------------------------
    # 2. FANTASY SHOP (CS-Cart: 40k Κατηγορία & Ενεργά Promotions)
    # ----------------------------------------------------
    async def fetch_fantasy_shop(self, session: aiohttp.ClientSession, min_discount: int = 10) -> list[dict]:
        deals = []
        base = "https://www.fantasy-shop.gr/"
        pages = [
            "https://www.fantasy-shop.gr/paixnidia-stratigikis-miniatoures/warhammer-40k/40k-wargame/?items_per_page=96&sort_by=timestamp&sort_order=desc",
        ]
        for url in pages:
            try:
                async with session.get(url, headers=self.headers, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                    if resp.status != 200:
                        print(f"[Deals] Fantasy Shop HTTP {resp.status}")
                        continue
                    soup = BeautifulSoup(await resp.text(), "html.parser")
                    for card in soup.select(".ty-grid-list__item"):
                        old_el = card.select_one(".ty-list-price, .ty-strike")
                        new_el = card.select_one(".ty-price .ty-price-num")
                        title_el = card.select_one("a.product-title")
                        if not (old_el and new_el and title_el):
                            continue
                        old_p = parse_price(old_el.get_text())
                        new_p = parse_price(new_el.get_text())
                        if not old_p or not new_p or new_p >= old_p:
                            continue
                        discount = round((1 - new_p / old_p) * 100)
                        if discount < min_discount:
                            continue
                        img_el = card.select_one("img")
                        img_url = img_el.get("data-src") or img_el.get("src") if img_el else None
                        deals.append({
                            "store": "Fantasy Shop",
                            "title": title_el.get_text(strip=True),
                            "url": urljoin(base, title_el["href"]),
                            "old_price": old_p,
                            "new_price": new_p,
                            "discount": discount,
                            "image": urljoin(base, img_url) if img_url else None,
                            "color": discord.Color.orange(),
                        })
                await asyncio.sleep(1.5)
            except Exception as e:
                print(f"[Deals] Fantasy Shop error: {e}")
        return deals

    # ----------------------------------------------------
    # 3. MINI VAULT (OpenCart: Φίλτρο >20% για να αγνοεί το standard -20%)
    # ----------------------------------------------------
    async def fetch_minivault(self, session: aiohttp.ClientSession, min_discount: int = 25) -> list[dict]:
        deals = []
        base = "https://www.minivault.gr/"
        url = "https://www.minivault.gr/warhammer-40k?limit=100"
        try:
            async with session.get(url, headers=self.headers, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                if resp.status != 200:
                    print(f"[Deals] Mini Vault HTTP {resp.status}")
                    return deals
                soup = BeautifulSoup(await resp.text(), "html.parser")
                for card in soup.select(".product-thumb, .product-layout"):
                    old_el = card.select_one(".price-old")
                    new_el = card.select_one(".price-new")
                    link_el = card.select_one(".name a, h4 a")
                    if not (old_el and new_el and link_el):
                        continue
                    old_p = parse_price(old_el.get_text())
                    new_p = parse_price(new_el.get_text())
                    if not old_p or not new_p or new_p >= old_p:
                        continue
                    discount = round((1 - new_p / old_p) * 100)
                    if discount < min_discount:
                        continue
                    img_el = card.select_one("img")
                    img_url = img_el.get("data-src") or img_el.get("src") if img_el else None
                    deals.append({
                        "store": "Mini Vault",
                        "title": link_el.get_text(strip=True),
                        "url": urljoin(base, link_el["href"]),
                        "old_price": old_p,
                        "new_price": new_p,
                        "discount": discount,
                        "image": urljoin(base, img_url) if img_url else None,
                        "color": discord.Color.teal(),
                    })
        except Exception as e:
            print(f"[Deals] Mini Vault error: {e}")
        return deals

    # ----------------------------------------------------
    # ΚΕΝΤΡΙΚΗ ΣΑΡΩΣΗ & ΑΠΟΣΤΟΛΗ ΣΤΟ DISCORD
    # ----------------------------------------------------
    async def scan_all_stores(self, dry_run: bool = False) -> tuple[int, int]:
        all_deals = []
        async with aiohttp.ClientSession() as session:
            all_deals.extend(await self.fetch_monokeros(session, min_discount=10))
            await asyncio.sleep(1.5)
            all_deals.extend(await self.fetch_fantasy_shop(session, min_discount=10))
            await asyncio.sleep(1.5)
            all_deals.extend(await self.fetch_minivault(session, min_discount=25))

        if dry_run:
            return len(all_deals), 0

        # Αν η βάση είναι τελείως άδεια (1η φορά), κάνουμε seed χωρίς spam
        is_first_seed = deals_col.count_documents({}) == 0
        channel = self.bot.get_channel(self.deals_channel_id)
        posted = 0

        for deal in all_deals:
            existing = deals_col.find_one({"_id": deal["url"]})
            # Στέλνουμε μόνο αν είναι νέα προσφορά ή αν έπεσε κι άλλο η τιμή
            if existing and deal["new_price"] >= existing.get("new_price", 0):
                continue

            deals_col.update_one(
                {"_id": deal["url"]},
                {
                    "$set": {
                        "store": deal["store"],
                        "title": deal["title"],
                        "old_price": deal["old_price"],
                        "new_price": deal["new_price"],
                        "discount": deal["discount"],
                        "updated_at": datetime.datetime.now(TZ_GREECE).isoformat(),
                    }
                },
                upsert=True,
            )

            if is_first_seed or not channel:
                continue

            embed = discord.Embed(
                title=f"🏷️ -{deal['discount']}% | {deal['title']}",
                url=deal["url"],
                description=(
                    f"**Κατάστημα:** {deal['store']}\n"
                    f"**Τιμή:** ~~{deal['old_price']:.2f}€~~ → **{deal['new_price']:.2f}€**"
                ),
                color=deal["color"],
            )
            if deal.get("image"):
                embed.set_thumbnail(url=deal["image"])
            embed.set_footer(text="Glorious Deals Radar • Οι τιμές ενδέχεται να αλλάξουν")

            await channel.send(embed=embed)
            posted += 1
            await asyncio.sleep(2)

        return len(all_deals), posted

    @tasks.loop(time=DEAL_CHECK_TIMES)
    async def check_deals_task(self):
        print("\n--- 🏷️ ΣΑΡΩΣΗ ΠΡΟΣΦΟΡΩΝ 40K ---")
        found, posted = await self.scan_all_stores(dry_run=False)
        print(f"[Deals] Βρέθηκαν {found} προσφορές | Στάλθηκαν {posted} νέες.")

    @check_deals_task.before_loop
    async def before_check_deals(self):
        await self.bot.wait_until_ready()

    # ----------------------------------------------------
    # ADMIN SLASH COMMAND ΓΙΑ ΔΟΚΙΜΗ / ΧΕΙΡΟΚΙΝΗΤΟ ΕΛΕΓΧΟ
    # ----------------------------------------------------
    @app_commands.command(name="check_deals", description="Χειροκίνητος έλεγχος προσφορών (Admins Only)")
    @app_commands.checks.has_permissions(administrator=True)
    @app_commands.describe(dry_run="True για δοκιμή χωρίς αποστολή μηνυμάτων στο κανάλι")
    async def check_deals_cmd(self, interaction: discord.Interaction, dry_run: bool = True):
        await interaction.response.defer(ephemeral=True)
        found, posted = await self.scan_all_stores(dry_run=dry_run)
        if dry_run:
            await interaction.followup.send(
                f"🔍 **Dry Run ολοκληρώθηκε:** Εντοπίστηκαν **{found}** ενεργές εκπτώσεις (δεν στάλθηκαν στο κανάλι).",
                ephemeral=True,
            )
        else:
            await interaction.followup.send(
                f"✅ **Έλεγχος ολοκληρώθηκε:** Βρέθηκαν **{found}** εκπτώσεις, δημοσιεύτηκαν **{posted}** νέες.",
                ephemeral=True,
            )


async def setup(bot: commands.Bot):
    await bot.add_cog(DealsTracker(bot))