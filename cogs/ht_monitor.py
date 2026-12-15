import asyncio
import datetime
import os
import re
from urllib.parse import urljoin, urlparse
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
ht_col = db["HellenicTrain"]

TZ_GREECE = ZoneInfo("Europe/Athens")
PRESS_URL = "https://www.hellenictrain.gr/press/"

ALERT_CHANNEL_ID = 1416775397940531220

MY_USER_ID = 522869870178729985

# Προαιρετικό: λέξεις-κλειδιά για κόκκινο 🚨 alert (άφησέ το () για όλες τις ανακοινώσεις)
def normalize_greek(text: str) -> str:
    """Μετατρέπει σε πεζά και αφαιρεί τόνους (π.χ. 'Χαλκίδα' -> 'χαλκιδα')."""
    nfd = unicodedata.normalize("NFD", text.lower())
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")


# Ρίζες λέξεων (χωρίς τόνους) για Χαλκίδα-Αθήνα & αλλαγές δρομολογίων
PRIORITY_KEYWORDS: tuple[str, ...] = (
    # Γραμμή Χαλκίδα – Αθήνα
    "χαλκιδ",
    # Αλλαγές / τροποποιήσεις δρομολογίων
    "αλλαγ",            # αλλαγή, αλλαγές
    "τροποποιησ",       # τροποποίηση, τροποποιήσεις
    "νεα δρομολογ",     # νέα δρομολόγια
    "νεο δρομολογ",     # νέο δρομολόγιο
    "προγραμμα δρομολογ",
    "ωραρι",            # ωράριο, ωράρια
    "ρυθμισ",           # κυκλοφοριακές ρυθμίσεις
    "ακυρωσ",           # ακύρωση, ακυρώσεις
    "αναστολ",          # αναστολή
    "διακοπ",           # διακοπή, διακοπές
    "καθυστερησ",       # καθυστέρηση, καθυστερήσεις
)

SKIP_TEXTS = {
    "περισσότερα", "διαβάστε περισσότερα", "read more",
    "επόμενο", "προηγούμενο", "next", "previous", "press", "τύπος",
}


class HellenicTrainMonitor(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "el-GR,el;q=0.9,en-US;q=0.8,en;q=0.7",
        }

    async def cog_load(self):
        self.monitor_press.start()

    def cog_unload(self):
        self.monitor_press.cancel()

    def _is_valid_article_url(self, full_url: str) -> bool:
        parsed = urlparse(full_url)
        if "hellenictrain.gr" not in parsed.netloc:
            return False
        path = parsed.path.rstrip("/")
        if not path or path in ("/press", "/el/press", "/en/press"):
            return False
        if parsed.query and "page=" in parsed.query and path.endswith("/press"):
            return False
        return True

    def _clean_title(self, raw_title: str) -> str:
        cleaned = re.sub(
            r"\s*(Διαβάστε\s+)?Περισσότερα\s*\.?$", "", raw_title, flags=re.IGNORECASE
        )
        return re.sub(r"\s+", " ", cleaned).strip()

    def _extract_announcements(self, html: str) -> list[dict]:
        soup = BeautifulSoup(html, "html.parser")
        root = soup.find("main") or soup
        items = []
        seen_urls = set()

        containers = root.select("article, .views-row, .press-item, .news-item, .node--type-press-release")
        for box in containers:
            link_el = box.select_one(
                "h1 a[href], h2 a[href], h3 a[href], h4 a[href], "
                ".views-field-title a[href], a[href*='/press/'], a[href]"
            )
            if not link_el:
                continue

            full_url = urljoin(PRESS_URL, link_el["href"].strip()).split("#")[0]
            if not self._is_valid_article_url(full_url) or full_url in seen_urls:
                continue

            heading = box.select_one("h1, h2, h3, h4, .views-field-title")
            raw_title = heading.get_text(" ", strip=True) if heading else link_el.get_text(" ", strip=True)
            title = self._clean_title(raw_title)
            if len(title) < 6 or title.lower() in SKIP_TEXTS:
                continue

            date_el = box.select_one("time, .date, .views-field-created, .field--name-created")
            date_txt = date_el.get_text(" ", strip=True) if date_el else ""

            seen_urls.add(full_url)
            items.append({"title": title, "url": full_url, "date": date_txt})

        if len(items) < 2:
            for link_el in root.select("a[href]"):
                href = link_el["href"].strip()
                full_url = urljoin(PRESS_URL, href).split("#")[0]
                if "/press/" not in urlparse(full_url).path:
                    continue
                if not self._is_valid_article_url(full_url) or full_url in seen_urls:
                    continue

                title = self._clean_title(link_el.get_text(" ", strip=True))
                if len(title) < 10 or title.lower() in SKIP_TEXTS:
                    continue

                seen_urls.add(full_url)
                items.append({"title": title, "url": full_url, "date": ""})

        return items[:20]

    async def fetch_press_page(self) -> tuple[int, list[dict], str | None]:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    PRESS_URL,
                    headers=self.headers,
                    timeout=aiohttp.ClientTimeout(total=20),
                ) as resp:
                    if resp.status != 200:
                        return resp.status, [], f"HTTP {resp.status}"
                    html = await resp.text()
                    items = self._extract_announcements(html)
                    return resp.status, items, None
        except Exception as e:
            return 0, [], str(e)

    async def _send_channel_alert(self, embed: discord.Embed, header: str) -> tuple[bool, str | None]:
        try:
            channel = self.bot.get_channel(ALERT_CHANNEL_ID)
            if channel is None:
                channel = await self.bot.fetch_channel(ALERT_CHANNEL_ID)

            await channel.send(
                content=f"<@{MY_USER_ID}> {header}",
                embed=embed,
                allowed_mentions=discord.AllowedMentions(users=True),
            )
            return True, None
        except Exception as e:
            return False, str(e)

    # ----------------------------------------------------
    # ΑΥΤΟΜΑΤΟΣ ΕΛΕΓΧΟΣ ΚΑΘΕ 30 ΛΕΠΤΑ
    # ----------------------------------------------------
    @tasks.loop(minutes=30)
    async def monitor_press(self):
        status, items, error = await self.fetch_press_page()
        if error or not items:
            print(f"⚠️ [HT Monitor] Σφάλμα ή κενή απάντηση: {error or '0 items'} (HTTP {status})")
            return

        is_first_seed = ht_col.count_documents({}) == 0
        now_iso = datetime.datetime.now(TZ_GREECE).isoformat()

        for item in reversed(items):
            if ht_col.find_one({"_id": item["url"]}):
                continue

            ht_col.insert_one(
                {
                    "_id": item["url"],
                    "title": item["title"],
                    "date": item["date"],
                    "found_at": now_iso,
                }
            )

            if is_first_seed:
                continue

            norm_title = normalize_greek(item["title"])
            is_priority = any(kw in norm_title for kw in PRIORITY_KEYWORDS)
            header = (
                "🚨 **ΣΗΜΑΝΤΙΚΗ ΑΝΑΚΟΙΝΩΣΗ HELLENIC TRAIN!**"
                if is_priority
                else "🚆 **Νέα Ανακοίνωση — Hellenic Train**"
            )

            desc = f"Πατήστε τον τίτλο για να ανοίξετε την ανακοίνωση.\n🔗 {item['url']}"
            if item["date"]:
                desc = f"📅 **Ημερομηνία:** {item['date']}\n\n{desc}"

            embed = discord.Embed(
                title=item["title"][:256],
                url=item["url"],
                description=desc,
                color=discord.Color.red() if is_priority else discord.Color.blue(),
            )
            embed.set_footer(text=f"Εντοπίστηκε: {datetime.datetime.now(TZ_GREECE).strftime('%d/%m/%Y %H:%M:%S')}")

            ok, err = await self._send_channel_alert(embed=embed, header=header)
            if ok:
                print(f"✅ [HT Monitor] Εστάλη ειδοποίηση για: {item['title']}")
            else:
                print(f"❌ [HT Monitor] Αποτυχία αποστολής στο κανάλι: {err}")
            await asyncio.sleep(1.5)

        if is_first_seed:
            print(f"🌱 [HT Monitor] Αρχικοποίηση ολοκληρώθηκε με {len(items)} υπάρχουσες ανακοινώσεις.")

    @monitor_press.before_loop
    async def before_monitor_press(self):
        await self.bot.wait_until_ready()

    # ----------------------------------------------------
    # /check_ht : ΔΙΑΓΝΩΣΤΙΚΟΣ ΕΛΕΓΧΟΣ & TEST ALERT (ADMINS ONLY)
    # ----------------------------------------------------
    @app_commands.command(name="check_ht", description="Έλεγχος σύνδεσης με hellenictrain.gr/press (Admins Only)")
    @app_commands.checks.has_permissions(administrator=True)
    @app_commands.describe(send_test_alert="True για δοκιμαστική ειδοποίηση με mention στο ιδιωτικό κανάλι")
    async def check_ht_cmd(self, interaction: discord.Interaction, send_test_alert: bool = False):
        await interaction.response.defer(ephemeral=True)
        status, items, error = await self.fetch_press_page()

        if error:
            await interaction.followup.send(
                f"❌ **Αποτυχία ανάγνωσης** (`HTTP {status}`): `{error}`",
                ephemeral=True,
            )
            return

        lines = [
            f"• [{it['title'][:85]}](<{it['url']}>)" + (f" *({it['date']})*" if it["date"] else "")
            for it in items[:5]
        ]
        preview = "\n".join(lines) if lines else "*(Δεν εντοπίστηκαν links ανακοινώσεων στο HTML)*"

        test_note = ""
        if send_test_alert:
            test_embed = discord.Embed(
                title="✅ Test Ειδοποίησης Hellenic Train",
                description="Το ιδιωτικό κανάλι και το mention δουλεύουν κανονικά! Μόλις βγει νέα ανακοίνωση θα σου έρθει εδώ αμέσως.",
                color=discord.Color.green(),
            )
            ok, err = await self._send_channel_alert(embed=test_embed, header="🚆 **Test Notification**")
            test_note = (
                f"\n\n📢 **Test Alert:** Εστάλη επιτυχώς στο <#{ALERT_CHANNEL_ID}>!"
                if ok
                else f"\n\n❌ **Test Alert απέτυχε:** `{err}` (έλεγξε το `ALERT_CHANNEL_ID` και τα permissions του bot στο κανάλι)"
            )

        await interaction.followup.send(
            f"🔍 **Hellenic Train Check (`HTTP {status}`)**\n"
            f"Βρέθηκαν **{len(items)}** ανακοινώσεις στη σελίδα.\n\n"
            f"**5 πιο πρόσφατες:**\n{preview}{test_note}",
            ephemeral=True,
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(HellenicTrainMonitor(bot))