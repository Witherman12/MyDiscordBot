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
DEAL_CHECK_TIMES = [
    datetime.time(hour=h, minute=15, tzinfo=TZ_GREECE) for h in (9, 21)
]

PRICE_RE = re.compile(r"(\d+(?:[.,]\d{1,2})?)")


def parse_price(text: str | None) -> float | None:
    if not text:
        return None
    cleaned = text.replace("\xa0", " ").replace("€", "").strip()
    match = PRICE_RE.search(cleaned)
    if not match:
        return None
    return float(match.group(1).replace(",", "."))


def extract_all_prices(text: str | None) -> list[float]:
    if not text:
        return []
    cleaned = text.replace("\xa0", " ")
    vals = []
    for m in PRICE_RE.findall(cleaned):
        val = float(m.replace(",", "."))
        if val > 0:
            vals.append(val)
    return vals


class DealsTracker(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.deals_channel_id = 850011185314267177
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "el-GR,el;q=0.9,en-US;q=0.8,en;q=0.7",
        }

    async def cog_load(self):
        self.check_deals_task.start()

    def cog_unload(self):
        self.check_deals_task.cancel()

    # ----------------------------------------------------
    # 1. FANTASY SHOP (CS-Cart — διορθωμένο parsing τιμών)
    # ----------------------------------------------------
    async def fetch_fantasy_shop(
        self, session: aiohttp.ClientSession, min_discount: int = 10
    ) -> tuple[list[dict], str]:
        deals = []
        seen_urls = set()
        base = "https://www.fantasy-shop.gr/"
        pages = [
            "https://www.fantasy-shop.gr/paixnidia-stratigikis-miniatoures/warhammer-40k/40k-wargame/?items_per_page=96",
            "https://www.fantasy-shop.gr/paixnidia-stratigikis-miniatoures/warhammer-40k/40k-wargame/page-2/?items_per_page=96",
        ]
        total_cards = 0
        raw_sales = 0
        discount_badges = 0
        max_disc = 0
        last_status = 0
        badge_debug = []

        for url in pages:
            try:
                async with session.get(url, headers=self.headers, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                    last_status = resp.status
                    if resp.status != 200:
                        continue
                    soup = BeautifulSoup(await resp.text(), "html.parser")
                    cards = soup.select(".ty-grid-list__item")
                    total_cards += len(cards)

                    for card in cards:
                        has_badge = bool(
                            card.select_one(
                                ".ty-product-labels__item--discount, .ty-discount-label, .ty-strike"
                            )
                        )
                        if has_badge:
                            discount_badges += 1

                        title_el = card.select_one("a.product-title")
                        if not title_el:
                            continue

                        # Συλλογή υποψήφιων παλιών τιμών
                        old_vals = []
                        for el in card.select(".ty-strike, .ty-list-price, span[id^='sec_list_price_'], span[id^='sec_old_price_']"):
                            old_vals.extend(extract_all_prices(el.get_text(" ", strip=True)))

                        # Συλλογή υποψήφιων νέων τιμών (εξαιρώντας strike / save-price)
                        new_vals = []
                        for el in card.select("span[id^='sec_discounted_price_'], .ty-price"):
                            if el.find_parent(class_="ty-strike") or el.find_parent(class_="ty-save-price"):
                                continue
                            new_vals.extend(extract_all_prices(el.get_text(" ", strip=True)))

                        old_p = max(old_vals) if old_vals else None
                        new_p = min(new_vals) if new_vals else None

                        # Fallback: αν υπάρχει badge αλλά δεν βρέθηκαν ξεχωριστά, πάρε τις τιμές από το price block
                        if not (old_p and new_p and new_p < old_p):
                            price_block = card.select_one(".ty-grid-list__price")
                            if price_block:
                                raw_txt = price_block.get_text(" ", strip=True)
                                euro_nums = [
                                    float(m.replace(",", "."))
                                    for m in re.findall(r"(\d+(?:[.,]\d{1,2})?)\s*€", raw_txt)
                                    if float(m.replace(",", ".")) > 0
                                ]
                                unique_nums = sorted(set(euro_nums))
                                if len(unique_nums) >= 2:
                                    new_p = unique_nums[0]
                                    old_p = unique_nums[-1]
                                elif has_badge and len(badge_debug) < 2:
                                    badge_debug.append(raw_txt[:60])

                        if not old_p or not new_p or new_p >= old_p:
                            continue

                        full_url = urljoin(base, title_el["href"])
                        if full_url in seen_urls:
                            continue
                        seen_urls.add(full_url)

                        raw_sales += 1
                        discount = round((1 - new_p / old_p) * 100)
                        max_disc = max(max_disc, discount)
                        if discount < min_discount:
                            continue

                        img_el = card.select_one("img")
                        img_url = img_el.get("data-src") or img_el.get("src") if img_el else None
                        deals.append({
                            "store": "Fantasy Shop",
                            "title": title_el.get_text(strip=True),
                            "url": full_url,
                            "old_price": old_p,
                            "new_price": new_p,
                            "discount": discount,
                            "image": urljoin(base, img_url) if img_url else None,
                            "color": discord.Color.orange(),
                        })
                await asyncio.sleep(1.5)
            except Exception as e:
                return deals, f"Error: {e}"

        debug_note = f" | sample: `{'; '.join(badge_debug)}`" if badge_debug else ""
        return (
            deals,
            f"HTTP {last_status} | {total_cards} cards | {discount_badges} badges | {raw_sales} sales (max {max_disc}%) | **{len(deals)}** deals (≥{min_discount}%){debug_note}",
        )

    # ----------------------------------------------------
    # 2. MINI VAULT (OpenCart — φίλτρο ≥21% για αποφυγή του standard -20%)
    # ----------------------------------------------------
    async def fetch_minivault(
        self, session: aiohttp.ClientSession, min_discount: int = 21
    ) -> tuple[list[dict], str]:
        deals = []
        seen_urls = set()
        base = "https://www.minivault.gr/"
        pages = [
            "https://www.minivault.gr/warhammer-40k?limit=100&page=1",
            "https://www.minivault.gr/warhammer-40k?limit=100&page=2",
        ]
        total_cards = 0
        raw_sales = 0
        max_disc = 0
        last_status = 0

        for url in pages:
            try:
                async with session.get(url, headers=self.headers, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                    last_status = resp.status
                    if resp.status != 200:
                        continue
                    soup = BeautifulSoup(await resp.text(), "html.parser")
                    cards = soup.select(".product-thumb")
                    total_cards += len(cards)

                    for card in cards:
                        old_el = card.select_one(".price-old")
                        new_el = card.select_one(".price-new")
                        link_el = card.select_one(".name a, h4 a")
                        if not (old_el and new_el and link_el):
                            continue

                        old_p = parse_price(old_el.get_text())
                        new_p = parse_price(new_el.get_text())
                        if not old_p or not new_p or new_p >= old_p:
                            continue

                        full_url = urljoin(base, link_el["href"])
                        if full_url in seen_urls:
                            continue
                        seen_urls.add(full_url)

                        raw_sales += 1
                        discount = round((1 - new_p / old_p) * 100)
                        max_disc = max(max_disc, discount)
                        if discount < min_discount:
                            continue

                        img_el = card.select_one("img")
                        img_url = img_el.get("data-src") or img_el.get("src") if img_el else None
                        deals.append({
                            "store": "Mini Vault",
                            "title": link_el.get_text(strip=True),
                            "url": full_url,
                            "old_price": old_p,
                            "new_price": new_p,
                            "discount": discount,
                            "image": urljoin(base, img_url) if img_url else None,
                            "color": discord.Color.teal(),
                        })
                await asyncio.sleep(1.5)
            except Exception as e:
                return deals, f"Error: {e}"

        return (
            deals,
            f"HTTP {last_status} | {total_cards} cards | {raw_sales} sales (max {max_disc}%) | **{len(deals)}** deals (≥{min_discount}%)",
        )

    # ----------------------------------------------------
    # ΚΕΝΤΡΙΚΗ ΣΑΡΩΣΗ & ΑΠΟΣΤΟΛΗ ΣΤΟ DISCORD
    # ----------------------------------------------------
    async def scan_all_stores(
        self, dry_run: bool = False
    ) -> tuple[list[dict], int, dict[str, str]]:
        all_deals = []
        diagnostics = {}
        async with aiohttp.ClientSession() as session:
            f_deals, diagnostics["Fantasy Shop"] = await self.fetch_fantasy_shop(session, min_discount=10)
            all_deals.extend(f_deals)
            await asyncio.sleep(1.5)

            mv_deals, diagnostics["Mini Vault"] = await self.fetch_minivault(session, min_discount=21)
            all_deals.extend(mv_deals)

        if dry_run:
            return all_deals, 0, diagnostics

        channel = self.bot.get_channel(self.deals_channel_id)
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(self.deals_channel_id)
            except Exception as e:
                print(f"❌ [Deals] Δεν βρέθηκε το κανάλι {self.deals_channel_id}: {e}")
                return all_deals, 0, diagnostics

        posted = 0
        max_posts_per_run = 10

        for deal in all_deals:
            existing = deals_col.find_one({"_id": deal["url"]})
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

            if posted >= max_posts_per_run:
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

            try:
                await channel.send(embed=embed)
                posted += 1
                await asyncio.sleep(2)
            except Exception as e:
                print(f"❌ [Deals] Αποτυχία αποστολής embed στο Discord: {e}")

        return all_deals, posted, diagnostics

    @tasks.loop(time=DEAL_CHECK_TIMES)
    async def check_deals_task(self):
        print("\n--- 🏷️ ΣΑΡΩΣΗ ΠΡΟΣΦΟΡΩΝ 40K ---")
        deals, posted, diag = await self.scan_all_stores(dry_run=False)
        for store, info in diag.items():
            print(f"[Deals] {store}: {info}")
        print(f"[Deals] Σύνολο: {len(deals)} προσφορές | Στάλθηκαν {posted} νέες.")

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
        deals, posted, diag = await self.scan_all_stores(dry_run=dry_run)
        report = "\n".join(f"• **{store}:** {info}" for store, info in diag.items())

        preview = ""
        if dry_run and deals:
            sample_lines = [
                f"- **-{d['discount']}%** [{d['title']}](<{d['url']}>) ({d['old_price']:.2f}€ → **{d['new_price']:.2f}€** | {d['store']})"
                for d in deals[:5]
            ]
            preview = "\n\n**Δείγμα προσφορών:**\n" + "\n".join(sample_lines)

        if dry_run:
            await interaction.followup.send(
                f"🔍 **Dry Run ολοκληρώθηκε:** Εντοπίστηκαν **{len(deals)}** ενεργές εκπτώσεις.\n\n{report}{preview}",
                ephemeral=True,
            )
        else:
            await interaction.followup.send(
                f"✅ **Έλεγχος ολοκληρώθηκε:** Βρέθηκαν **{len(deals)}** εκπτώσεις, δημοσιεύτηκαν **{posted}** νέες.\n\n{report}",
                ephemeral=True,
            )


async def setup(bot: commands.Bot):
    await bot.add_cog(DealsTracker(bot))