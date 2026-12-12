"""
========================================
ΑΡΧΕΙΟ: fun.py (Cogs)
ΠΕΡΙΓΡΑΦΗ: Διαχειρίζεται τις ψυχαγωγικές και wargaming εντολές του bot.
ΕΝΤΟΛΕΣ:
 - !help           : Εμφανίζει την λίστα με όλες τις εντολές (Μενού Βοήθειας).
 - !adminhelp      : Εντολές αποκλειστικά για τους Inquisitors (Admins/Mods).
 - !glorious       : Στέλνει το ηχητικό της Glorious Melee Combat (mp3).
 - !counter        : Δείχνει το σκορ του Glorious Melee Combat.
 - !roll [αριθμός] : Ρίχνει d6 ζάρια με κρυπτογραφική τυχαιότητα.
 - !quote          : Στέλνει μια τυχαία (χωρίς επανάληψη) ατάκα από το lore του 40k.
 - !overwatch      : Στέλνει το flamer gif από τοπικό αρχείο.
 - !excuse         : Στέλνει μια τυχαία δικαιολογία.
 - !math           : Πιθανότητες ζαριών (Mathhammer).
 - !trivia         : Warhammer lore trivia.
 - !void           : Στέλνει κάποιον στο Custodes Void.
 - !sus [reply/@]  : Δικάζει δημόσια όποιον στέλνει sus περιεχόμενο.
========================================
"""

import discord
from discord.ext import commands
import secrets
import random
import os
import asyncio
import re
from typing import Literal, Optional
from discord import app_commands

class FunCommands(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        
        # --- Λίστα με Quotes ---
        self.quotes = [
            "«In the grim darkness of the far future, there is only war.»",
            "«The Emperor protects.»",
            "«Blood for the Blood God! Skulls for the Skull Throne!»",
            "«Hope is the first step on the road to disappointment.»",
            "«Knowledge is power, guard it well.»",
            "«An open mind is like a fortress with its gates unbarred and unguarded.»",
            "«Even in death, I still serve.»",
            "«Innocence proves nothing.»",
            "«Walk softly, and carry a big gun.»",
            "«Success is measured in blood; yours or your enemy's.»",
            "«To clean a component with a stained rag is a sin against the Machine God.»",
            "«Blessed is the mind too small for doubt.»",
            "«There is no such thing as innocence, only degrees of guilt.»",
            "«The Orks are the pinnacle of creation. For them, the great struggle is won.»",
            "«By the Emperor's decree, let heresy be met with fire.»",
            "«Fear denies faith.»",
            "«A coward dies a thousand deaths. A hero dies but once.»",
            "«For those who seek perfection there can be no rest on this side of the grave.»",
            "«Only the awkward questions are ever asked. The smooth ones answer themselves.»",
            "«Burn the heretic. Kill the mutant. Purge the unclean.»"
        ]
        random.shuffle(self.quotes)
        self.current_index = 0
        
        # --- Λίστα με Δικαιολογίες ---
        self.excuses = [
            "Τα ζάρια μου είχαν διαφθαρεί από το Warp! 🌀",
            "Είναι ξεκάθαρο... Ο Alpharius είχε παρεισφρήσει στα στρατεύματά μου! 🐍",
            "Το τραπέζι έγερνε προς την πλευρά του αντιπάλου! 📐",
            "Απλά έκανα tactical retreat για να τον παρασύρω σε παγίδα... στο επόμενο παιχνίδι! 🏃‍♂️",
            "Τα Machine Spirits των ζαριών μου με εγκατέλειψαν. Ξέχασα το ιερό λάδι. ⚙️",
            "Δεν έχασα, απλά ο Tzeentch άλλαξε το σχέδιο την τελευταία στιγμή! 🦅",
            "Όλος μου ο στρατός ήταν απλά ένα ολόγραμμα του Trazyn the Infinite! 💀",
            "Σκοπίμως έφερα άσσους, είναι όλα μέρος του Greater Good. 🐟",
            "Ο ήλιος χτυπούσε το τραπέζι και τύφλωνε τα μοντέλα μου! ☀️",
            "Η Ιερά Εξέταση μου απαγόρευσε να χρησιμοποιήσω την πραγματική μου στρατηγική. 👁️",
            "Το codex μου είναι ξεπερασμένο, περιμένω το dataslate για να δείξω την πραγματική μου δύναμη! 📖",
            "Ο Nurgle είχε αρρωστήσει τα ζάρια μου και δεν μπορούσαν να ρολάρουν πάνω από 2... 🤢"
        ]
        random.shuffle(self.excuses)
        self.current_excuse_index = 0
        
        # --- Λίστα με Ερωτήσεις Trivia ---
        self.trivia_questions = [
            {"q": "Which Primarch broke Leman Russ's back?", "a": ["magnus", "magnus the red"]},
            {"q": "Who was the Warmaster that led the great betrayal against the Emperor?", "a": ["horus", "horus lupercal"]},
            {"q": "Which Chaos God represents disease, decay, and despair?", "a": ["nurgle"]},
            {"q": "Which Xenos race fights for the 'Greater Good'?", "a": ["tau", "t'au"]},
            {"q": "Who is the famous Necron overlord who 'borrows' historical artifacts for his galleries?", "a": ["trazyn", "trazyn the infinite"]},
            {"q": "Which Primarch killed Sanguinius aboard the Vengeful Spirit?", "a": ["horus", "horus lupercal"]},
            {"q": "What is the name of the Chaos God of Blood, War, and Murder?", "a": ["khorne"]},
            {"q": "Which Primarch is the genetic father of the Blood Angels?", "a": ["sanguinius"]},
            {"q": "On which planet is the Emperor's Golden Throne located?", "a": ["terra", "holy terra"]},
            {"q": "What is the name of the small, mischievous daemons of Nurgle?", "a": ["nurglings", "nurgling"]},
            {"q": "Who is the Primarch of the Ultramarines?", "a": ["roboute guilliman", "guilliman"]},
            {"q": "Which Chaos God is known as the Prince of Pleasure and Excess?", "a": ["slaanesh"]},
            {"q": "What is the name of the Emperor's elite personal bodyguards?", "a": ["custodes", "adeptus custodes"]},
            {"q": "Which Xenos race travels the galaxy in massive living ships called Hive Fleets?", "a": ["tyranids", "tyranid"]},
            {"q": "What is the primary, deafening battle cry of the Orks?", "a": ["waaagh", "waaagh!"]},
            {"q": "Which Primarch is known as the Lord of Iron?", "a": ["perturabo"]},
            {"q": "What is the name of the dangerous, psychic dimension used for faster-than-light travel?", "a": ["warp", "the warp", "immaterium"]},
            {"q": "Who is the last Silent King of the Necrons?", "a": ["szarekh", "the silent king", "silent king"]},
            {"q": "Who was the powerful psyker and the Emperor's closest advisor that founded the Inquisition?", "a": ["malcador", "malcador the sigillite"]},
            {"q": "What is the name of the heavily armored planetary defense forces of the Imperium (often called the 'Hammer of the Emperor')?", "a": ["astra militarum", "imperial guard"]},
            {"q": "Which Primarch is known as the 'Night Haunter'?", "a": ["konrad curze", "curze"]},
            {"q": "What is the icy homeworld of the Space Wolves chapter?", "a": ["fenris"]},
            {"q": "What is the homeworld of the Ultramarines?", "a": ["macragge"]},
            {"q": "Who is the current Chapter Master of the Blood Angels, one of the oldest living Space Marines?", "a": ["dante", "commander dante"]},
            {"q": "What is the name of the all-female order of warriors who are completely psychic blanks (soulless)?", "a": ["sisters of silence"]},
            {"q": "Which Officio Assassinorum temple specializes in long-range sniper assassinations?", "a": ["vindicare", "vindicare temple"]},
            {"q": "Which Primarch forged the legendary hammer known as the Dawnbringer?", "a": ["vulkan"]},
            {"q": "What is the name of the heavily augmented cyborg infantry of the Adeptus Mechanicus?", "a": ["skitarii"]},
            {"q": "Which Space Marine Legion is proudly known as the '1st Legion'?", "a": ["dark angels"]},
            {"q": "Who is the Supreme Grand Master of the Grey Knights, trapped wandering the Warp?", "a": ["kaldor draigo", "draigo"]},
            {"q": "What is the ultimate Imperial sanction that completely destroys the biosphere of a corrupted planet?", "a": ["exterminatus"]},
            {"q": "What is the name of the ancient, walking robotic sarcophagi used by mortally wounded Space Marines?", "a": ["dreadnought", "dreadnoughts"]},
            {"q": "Which Chaos God is known as the Architect of Fate and Lord of Sorcery?", "a": ["tzeentch"]},
            {"q": "Which Chaos Space Marine Legion specializes in siege warfare, trenches, and heavy artillery?", "a": ["iron warriors"]},
            {"q": "Which Primarch is famously known as the 'Red Angel'?", "a": ["angron"]},
            {"q": "What is the name of Abaddon the Despoiler's massive flagship, formerly commanded by Horus?", "a": ["vengeful spirit", "the vengeful spirit"]},
            {"q": "What is the name of Nurgle's most famous, soul-corrupting plague?", "a": ["nurgle's rot", "nurgles rot"]},
            {"q": "Which Primarch of the Emperor's Children fell to Slaanesh in his pursuit of perfection?", "a": ["fulgrim"]},
            {"q": "Who is the Khârn the Betrayer's favored Chaos God?", "a": ["khorne"]},
            {"q": "Who are the twin gods worshipped by the Orks?", "a": ["gork and mork", "mork and gork"]},
            {"q": "Who is the biggest, most dangerous Ork Warboss currently leading the largest Waaagh! in the galaxy?", "a": ["ghazghkull", "ghazghkull thraka", "ghazghkull mag uruk thraka"]},
            {"q": "What living metal forms the bodies of the Necrons?", "a": ["necrodermis"]},
            {"q": "Who is the arrogant Necron Overlord known as the 'Stormlord'?", "a": ["imotekh", "imotekh the stormlord"]},
            {"q": "Which Aeldari (Eldar) God of War's avatar can be summoned into battle?", "a": ["khaine", "kaela mensha khaine"]},
            {"q": "What do Genestealer Cults commonly call the Tyranid Hive Fleet they worship?", "a": ["four armed emperor", "the four-armed emperor", "star children"]},
            {"q": "Which ruling caste of the T'au Empire leads their entire society?", "a": ["ethereal", "ethereals", "ethereal caste"]},
            {"q": "What is the name of the massive, labyrinthine dimension the Aeldari use to travel safely avoiding the Warp?", "a": ["webway", "the webway"]},
            {"q": "Which Drukhari (Dark Eldar) Supreme Overlord rules the dark city of Commorragh?", "a": ["asdrubael vect", "vect"]},
            {"q": "What is the name of the massive Tyranid bio-titans that tower over the battlefield?", "a": ["hierophant", "hierophant bio-titan"]},
            {"q": "Which Tyranid Hive Fleet was responsible for the devastation of the Ultramarines' homeworld in the First Tyrannic War?", "a": ["behemoth", "hive fleet behemoth"]}
        ]
        random.shuffle(self.trivia_questions)
        self.current_trivia_index = 0

    # --- ΕΝΤΟΛΗ: HELP ---
    @commands.command(name="help")
    async def custom_help(self, ctx):
        embed = discord.Embed(
            title="📜 **Αρχείο Εντολών (Help)**",
            description="Όλες οι διαθέσιμες εντολές του συστήματος και η λειτουργία τους:",
            color=discord.Color.from_rgb(0, 102, 204)
        )

        # Κατηγορία 1: Leveling & XP
        embed.add_field(
            name="📊 **Στατιστικά & Εμπειρία**",
            value=(
                "**`!rank [@user]`** - Εμφανίζει το Level & XP σου ή ενός άλλου παίκτη.\n"
                "**`!toprank`** - Το Leaderboard με τους 9 καλύτερους βετεράνους.\n"
                "**`!pray`** - Ημερήσια προσευχή για bonus XP."
            ),
            inline=False
        )

        # Κατηγορία 2: Tabletop & Match Tracking (Ανανεωμένο με Slash Commands)
        embed.add_field(
            name="⚔️ **Καταγραφή Μαχών & Factions**",
            value=(
                "**`/report`** - Κατάγραψε εύκολα τον νικητή/ηττημένο (Slash Command).\n"
                "**`/stats [Faction]`** - Win Rate & ιστορικό αγώνων (Slash Command).\n"
                "**`/top`** - Leaderboard με τα 5 καλύτερα Factions (Slash Command)."
            ),
            inline=False
        )

        # Κατηγορία 3: Βοηθήματα 40k
        embed.add_field(
            name="🎲 **Warhammer 40k Εργαλεία**",
            value=(
                "**`/math`** - Πλήρης υπολογιστής Mathhammer (Slash Command).\n"
                "**`!quote`** - Στέλνει μια τυχαία ατάκα από το lore του 40k.\n"
                "**`!trivia`** - Ξεκινάει ένα γρήγορο παιχνίδι 40k lore trivia."
            ),
            inline=False
        )

        # Κατηγορία 4: Γενέθλια
        embed.add_field(
            name="🎂 **Γενέθλια**",
            value=(
                "**`!setbday [ΗΗ/ΜΜ]`** - Δήλωσε τα γενέθλιά σου (π.χ. `!setbday 15/08`).\n"
                "**`!bday [@user]`** - Δες πότε έχει γενέθλια κάποιος.\n"
                "**`!bdaylist`** - Λίστα με όλα τα καταχωρημένα γενέθλια του server."
            ),
            inline=False
        )

        # Κατηγορία 5: Fun & Memes
        embed.add_field(
            name="🤡 **Fun & Διάφορα**",
            value=(
                "**`!glorious`** - Στέλνει το Glorious MP3.\n"
                "**`!counter`** - Δείχνει πόσες φορές έχει ειπωθεί Η Φράση.\n"
                "**`!roll [αριθμός]`** - Ρίχνει ζάρια. Ιδανικό για να λύνετε διαφορές.\n"
                "**`!overwatch`** - Όταν τα λόγια δεν αρκούν, το bot φέρνει Flamers.\n"
                "**`!excuse`** - Το bot σου δίνει την τέλεια δικαιολογία.\n"
                "**`!sus [reply ή @user]`** - Δικάζει δημόσια όποιον στέλνει περίεργο περιεχόμενο."
            ),
            inline=False
        )

        embed.set_footer(text=f"Αίτημα από τον {ctx.author.display_name} - The Emperor Protects.")
        await ctx.send(embed=embed)


    # --- ΕΝΤΟΛΗ: ADMIN HELP ---
    @commands.command(name="adminhelp")
    @commands.check_any(
        commands.has_permissions(administrator=True),
        commands.has_any_role("E.K.D.")
    )
    async def admin_help(self, ctx):
        embed = discord.Embed(
            title="🛑 **Inquisitorial Vault (Admin Commands)**",
            description="Εντολές αυστηρά περιορισμένες για το High Command του Server.",
            color=discord.Color.dark_red()
        )

        embed.add_field(
            name="⚙️ **Σύστημα & Δεδομένα**",
            value=(
                "**`!setlevel [@user] [level]`** - Ορίζει χειροκίνητα το Level κάποιου παίκτη.\n"
                "**`!setbday [ΗΗ/ΜΜ] [@user]`** - Ορίζει/αλλάζει τα γενέθλια κάποιου μέλους.\n"
                "**`/undo_report`** - Διαγράφει έναν αγώνα που καταγράφηκε λάθος (Slash Command).\n"
                "**`/backup`** - Κατεβάζει όλη τη βάση δεδομένων σε JSON αρχείο (Slash Command).\n"
                "**`/check_deals`** - Χειροκίνητος έλεγχος προσφορών 40k (Slash Command).\n"
                "**`!setup_roles`** - Δημιουργεί/Ενημερώνει το Live Panel καταμέτρησης των Factions."
            ),
            inline=False
        )
        
        embed.add_field(
            name="🎭 **Επικοινωνία, Roleplay & AI**",
            value=(
                "**`!say [#κανάλι] [κείμενο]`** - Το bot στέλνει το κείμενό σου στο κανάλι.\n"
                "**`!reply [LINK_ΜΗΝΥΜΑΤΟΣ] [κείμενο]`** - Το bot κάνει απευθείας reply στο μήνυμα.\n"
                "**`!on`** - Ενεργοποιεί το AI chatbot.\n"
                "**`!off`** - Απενεργοποιεί το AI (Sleep Mode).\n"
                "**`!reset`** - Καθαρίζει τη μνήμη συζητήσεων του AI (Memory Wipe)."
            ),
            inline=False
        )

        embed.add_field(
            name="🔨 **Moderation & Ποινές**",
            value=(
                "**`!void [@user]`** - Στέλνει τον χρήστη στο Void.\n"
                "*Soon*"
            ),
            inline=False
        )

        embed.set_thumbnail(url="https://cdn.discordapp.com/attachments/850011185314267177/1528866771438931968/ilviymd6q1xe1.jpg?ex=6a5fdba3&is=6a5e8a23&hm=a746ff54b008d6871af13ad636f1dd3f99cdd2e5ecd2ce77b2761b7c2e8f6e91&")
        embed.set_footer(text=f"Inquisitor {ctx.author.display_name}, authorization accepted.")
        
        await ctx.send(embed=embed)

    # --- ERROR HANDLER ΓΙΑ ΤΟ ADMIN HELP ---
    @admin_help.error
    async def admin_help_error(self, ctx, error):
        if isinstance(error, commands.CheckAnyFailure) or isinstance(error, commands.MissingPermissions):
            await ctx.send("⛔ **HERESY DETECTED!** Δεν έχεις το Inquisitorial Clearance για αυτή την εντολή.")

    # --- ΕΝΤΟΛΗ: GLORIOUS (MP3) ---
    @commands.command(name="glorious")
    async def send_glorious_mp3(self, ctx):
        try:
            audio_file = discord.File("glorious.mp3")
            await ctx.send("🎶 **GLORIOUS MELEE COMBAT!**", file=audio_file)
        except FileNotFoundError:
            await ctx.send("❌ Error: Το αρχείο `glorious.mp3` δεν βρέθηκε στα αρχεία του bot!")
        
    # --- ΕΝΤΟΛΗ: ΖΑΡΙΑ ---
    @commands.command(name="roll")
    async def roll_dice(self, ctx, amount: int = 1):  
        if amount <= 0:
            await ctx.send("❌ Πρέπει να ρίξεις τουλάχιστον 1 ζάρι!")
            return
        if amount > 100:
            await ctx.send("❌ Πολλά ζάρια! Το όριο είναι 100 τη φορά.")
            return

        rolls = [secrets.choice(range(1, 7)) for _ in range(amount)]
        total = sum(rolls)
        rolls_str = ", ".join(map(str, rolls))

        await ctx.send(
            f"🎲 Ο **{ctx.author.display_name}** έριξε **{amount}** ζάρια!\n"
            f"Αποτελέσματα: **{rolls_str}**\n"
            f"Σύνολο: **{total}**"
        )

    # --- ΕΝΤΟΛΗ: QUOTE ---
    @commands.command(name="quote")
    async def send_quote(self, ctx):  
        if self.current_index >= len(self.quotes):
            random.shuffle(self.quotes)
            self.current_index = 0

        await ctx.send(f"📜 {self.quotes[self.current_index]}")
        self.current_index += 1

    # --- ΕΝΤΟΛΗ: OVERWATCH ---
    @commands.command(name="overwatch")
    async def overwatch_gif(self, ctx):  
        if os.path.exists("flamer.gif"):
            with open("flamer.gif", "rb") as f:
                picture = discord.File(f)
            await ctx.send(f"🔥 **OVERWATCH!** Ο **{ctx.author.display_name}** ανάβει τα Flamers!", file=picture)
        else:
            await ctx.send("❌ Σφάλμα: Δεν βρέθηκε το αρχείο `flamer.gif`!")

    # --- ΕΝΤΟΛΗ: EXCUSE ---
    @commands.command(name="excuse")
    async def defeat_excuse(self, ctx):
        if self.current_excuse_index >= len(self.excuses):
            random.shuffle(self.excuses)
            self.current_excuse_index = 0
            
        chosen_excuse = self.excuses[self.current_excuse_index]
        self.current_excuse_index += 1
        
        await ctx.send(f"«*{chosen_excuse}*»")

    #--- ΕΝΤΟΛΗ: MATHHAMMER (11th Edition) ---
    def _parse_dice(self, expr: str) -> Optional[float]:
        """Μετατρέπει αριθμούς ή ζάρια (π.χ. 10, d6, 2d6+3, d3) στον μέσο όρο τους."""
        expr = expr.lower().replace(" ", "")
        if re.fullmatch(r"\d+(\.\d+)?", expr):
            val = float(expr)
            return val if val > 0 else None

        match = re.fullmatch(r"(\d*)d(\d+)([+-]\d+)?", expr)
        if not match:
            return None

        count = int(match.group(1)) if match.group(1) else 1
        sides = int(match.group(2))
        mod = int(match.group(3)) if match.group(3) else 0
        if count <= 0 or sides <= 0:
            return None

        avg = count * ((sides + 1) / 2.0) + mod
        return avg if avg > 0 else None

    # --- SLASH COMMAND: /math (11th Edition Mathhammer) ---
    @app_commands.command(name="math", description="Υπολογιστής Mathhammer (11th Edition)")
    @app_commands.describe(
        attacks="Number of attacks or dice (e.g., 10, d6, 2d6+3)",
        skill="BS / WS or Auto-Hit (Torrent)",
        strength="Weapon Strength (S)",
        toughness="Target Toughness (T)",
        ap="Armor Penetration (AP)",
        save="Target Armor Save (Sv)",
        damage="Damage per wound or dice (e.g., 1, 2, d3, d6+1)",
        invuln="Target Invulnerable Save (optional)",
        fnp="Target Feel No Pain (optional)",
        reroll_hits="Hit roll rerolls (optional)",
        reroll_wounds="Wound roll rerolls / Twin-Linked (optional)",
        lethal_hits="Enable Lethal Hits (optional)",
        devastating_wounds="Enable Devastating Wounds (optional)",
        sustained_hits="Sustained Hits value, e.g., 1, 2, or d3 (optional)",
        crit_hit="Critical Hit threshold (default 6+)",
        crit_wound="Critical Wound / Anti-X threshold (default 6+)",
    )
    async def mathhammer(
        self,
        interaction: discord.Interaction,
        attacks: str,
        skill: Literal["2+", "3+", "4+", "5+", "6+", "Auto (Torrent)"],
        strength: app_commands.Range[int, 1, 30],
        toughness: app_commands.Range[int, 1, 30],
        ap: Literal["0", "-1", "-2", "-3", "-4", "-5", "-6"],
        save: Literal["2+", "3+", "4+", "5+", "6+", "None (7+)"],
        damage: str,
        invuln: Optional[Literal["2++", "3++", "4++", "5++", "6++"]] = None,
        fnp: Optional[Literal["2+++", "3+++", "4+++", "5+++", "6+++"]] = None,
        reroll_hits: Optional[Literal["Reroll 1s", "Reroll All"]] = None,
        reroll_wounds: Optional[Literal["Reroll 1s", "Reroll All / Twin-Linked"]] = None,
        lethal_hits: bool = False,
        devastating_wounds: bool = False,
        sustained_hits: Optional[str] = None,
        crit_hit: Literal["6+", "5+", "4+"] = "6+",
        crit_wound: Literal["6+", "5+", "4+", "3+", "2+"] = "6+",
    ):
        # Έλεγχος πεδίων με ζάρια
        attacks_val = self._parse_dice(attacks)
        if attacks_val is None:
            await interaction.response.send_message(
                "❌ Μη έγκυρο **Attacks**! Δοκίμασε αριθμό ή ζάρια (π.χ. `10`, `d6`, `2d6+3`).",
                ephemeral=True,
            )
            return

        damage_val = self._parse_dice(damage)
        if damage_val is None:
            await interaction.response.send_message(
                "❌ Μη έγκυρο **Damage**! Δοκίμασε αριθμό ή ζάρια (π.χ. `1`, `2`, `d3`, `d6+1`).",
                ephemeral=True,
            )
            return

        sustained_val = 0.0
        if sustained_hits is not None:
            parsed_sus = self._parse_dice(sustained_hits)
            if parsed_sus is None:
                await interaction.response.send_message(
                    "❌ Μη έγκυρο **Sustained Hits**! Βάλε αριθμό ή ζάρι (π.χ. `1`, `2`, `d3`).",
                    ephemeral=True,
                )
                return
            sustained_val = parsed_sus

        # 1. HIT ROLL
        is_torrent = skill == "Auto (Torrent)"
        crit_hit_val = int(crit_hit[0])

        if is_torrent:
            p_norm_hit = 1.0
            p_crit_hit = 0.0
        else:
            skill_val = int(skill[0])
            if skill_val <= crit_hit_val:
                p_crit_base = (7 - crit_hit_val) / 6.0
                p_norm_base = (crit_hit_val - skill_val) / 6.0
                p_miss = (skill_val - 1) / 6.0
            else:
                p_crit_base = (7 - crit_hit_val) / 6.0
                p_norm_base = 0.0
                p_miss = (crit_hit_val - 1) / 6.0

            hit_mult = 1.0
            if reroll_hits == "Reroll All":
                hit_mult += p_miss
            elif reroll_hits == "Reroll 1s":
                hit_mult += 1 / 6.0

            p_norm_hit = p_norm_base * hit_mult
            p_crit_hit = p_crit_base * hit_mult

        expected_hits = attacks_val * (p_norm_hit + p_crit_hit * (1.0 + sustained_val))
        auto_wounds = attacks_val * p_crit_hit if lethal_hits else 0.0
        hits_rolling_to_wound = attacks_val * (
            p_norm_hit + p_crit_hit * sustained_val + (0.0 if lethal_hits else p_crit_hit)
        )

        # 2. WOUND ROLL
        if strength >= toughness * 2:
            wound_target = 2
        elif strength > toughness:
            wound_target = 3
        elif strength == toughness:
            wound_target = 4
        elif strength * 2 <= toughness:
            wound_target = 6
        else:
            wound_target = 5

        crit_wound_val = int(crit_wound[0])
        if wound_target <= crit_wound_val:
            p_crit_w_base = (7 - crit_wound_val) / 6.0
            p_norm_w_base = (crit_wound_val - wound_target) / 6.0
            p_fail_w = (wound_target - 1) / 6.0
        else:
            p_crit_w_base = (7 - crit_wound_val) / 6.0
            p_norm_w_base = 0.0
            p_fail_w = (crit_wound_val - 1) / 6.0

        wound_mult = 1.0
        if reroll_wounds == "Reroll All / Twin-Linked":
            wound_mult += p_fail_w
        elif reroll_wounds == "Reroll 1s":
            wound_mult += 1 / 6.0

        p_norm_w = p_norm_w_base * wound_mult
        p_crit_w = p_crit_w_base * wound_mult

        if devastating_wounds:
            dev_wounds = hits_rolling_to_wound * p_crit_w
            normal_wounds = auto_wounds + hits_rolling_to_wound * p_norm_w
        else:
            dev_wounds = 0.0
            normal_wounds = auto_wounds + hits_rolling_to_wound * (p_norm_w + p_crit_w)

        expected_wounds = normal_wounds + dev_wounds

        # 3. SAVING THROW
        ap_val = abs(int(ap))
        sv_val = 7 if save.startswith("None") else int(save[0])
        inv_val = int(invuln[0]) if invuln else None

        eff_armor = sv_val + ap_val
        if inv_val is not None:
            final_save = min(eff_armor, inv_val)
            used_invuln = inv_val <= eff_armor
        else:
            final_save = eff_armor
            used_invuln = False

        if final_save >= 7:
            p_fail_save = 1.0
            save_label = "Κανένα (7+)"
        else:
            final_save = max(2, final_save)
            p_fail_save = (final_save - 1) / 6.0
            save_label = f"{final_save}++ (Invuln)" if used_invuln else f"{final_save}+"

        unsaved_normal = normal_wounds * p_fail_save
        total_unsaved = unsaved_normal + dev_wounds

        # 4. DAMAGE & FEEL NO PAIN
        raw_damage = total_unsaved * damage_val
        if fnp is not None:
            fnp_val = int(fnp[0])
            final_damage = raw_damage * ((fnp_val - 1) / 6.0)
        else:
            final_damage = raw_damage

        # ΜΟΡΦΟΠΟΙΗΣΗ EMBED
        atk_disp = attacks.upper() if "d" in attacks.lower() else f"{attacks_val:g}"
        if "d" in attacks.lower():
            atk_disp += f" (μ.ο. {attacks_val:g})"

        dmg_disp = damage.upper() if "d" in damage.lower() else f"{damage_val:g}"
        if "d" in damage.lower():
            dmg_disp += f" (μ.ο. {damage_val:g})"

        active_flags = []
        if lethal_hits:
            active_flags.append("Lethal Hits")
        if sustained_val > 0:
            active_flags.append(f"Sustained Hits {sustained_hits.upper()}")
        if devastating_wounds:
            active_flags.append("Devastating Wounds")
        if crit_hit != "6+" and not is_torrent:
            active_flags.append(f"Crit Hit {crit_hit}")
        if crit_wound != "6+":
            active_flags.append(f"Crit Wound / Anti {crit_wound}")
        if reroll_hits:
            active_flags.append(f"{reroll_hits} (Hit)")
        if reroll_wounds:
            active_flags.append(f"{reroll_wounds} (Wound)")
        if invuln:
            active_flags.append(f"{invuln} Invuln")
        if fnp:
            active_flags.append(f"{fnp} FNP")

        profile_text = (
            f"**A:** {atk_disp} | **Hit:** {skill} | **S:** {strength} vs **T:** {toughness} ({wound_target}+)\n"
            f"**AP:** {ap} | **Save:** {save} → **{save_label}** | **D:** {dmg_disp}"
        )

        results_lines = [
            f"🎯 Αναμενόμενα Hits: **{expected_hits:.2f}**",
            f"🩸 Αναμενόμενα Wounds: **{expected_wounds:.2f}**"
            + (f" *(εκ των οποίων **{dev_wounds:.2f}** Devastating)*" if devastating_wounds else ""),
            f"🛡️ Πέρασαν το Save (Unsaved): **{total_unsaved:.2f}**",
            f"💥 Αναμενόμενο Damage: **{final_damage:.2f}**"
            + (f" *(μετά το {fnp} FNP)*" if fnp else ""),
        ]

        embed = discord.Embed(
            title="🧮 Mathhammer Report",
            description=profile_text,
            color=discord.Color.gold(),
        )
        embed.add_field(name="Αποτελέσματα", value="\n".join(results_lines), inline=False)
        if active_flags:
            embed.add_field(name="⚡ Ενεργοί Κανόνες", value=" • ".join(active_flags), inline=False)
        embed.set_footer(text="11th Edition Mathhammer • Υπολογισμός μέσων όρων (χωρίς overkill)")

        await interaction.response.send_message(embed=embed)
        
    # --- ΕΝΤΟΛΗ: TRIVIA ---
    @commands.command(name="trivia")
    async def trivia_game(self, ctx):
        if self.current_trivia_index >= len(self.trivia_questions):
            random.shuffle(self.trivia_questions)
            self.current_trivia_index = 0
            
        q_data = self.trivia_questions[self.current_trivia_index]
        self.current_trivia_index += 1
        
        await ctx.send(
            f"🧠 **Warhammer 40k Trivia!** 🧠\n"
            f"Έχετε **30 sec** να γράψετε τη σωστή απάντηση!\n\n"
            f"**Question:** {q_data['q']}"
        )
        
        def check(m):
            if m.channel != ctx.channel or m.author.bot:
                return False
            user_ans = m.content.lower().strip()
            return any(correct_ans in user_ans for correct_ans in q_data['a'])
            
        try:
            msg = await self.bot.wait_for('message', timeout=30.0, check=check)
        except asyncio.TimeoutError:
            correct_answers = " / ".join(q_data['a']).title()
            await ctx.send(f"⏳ Τέλος χρόνου! Κανείς δεν βρήκε την απάντηση.\nΤο σωστό ήταν: **{correct_answers}**.")
        else:
            await ctx.send(f"🎉 Ο **{msg.author.display_name}**! Έδωσε τη σωστή απάντηση!")

    # --- ΕΝΤΟΛΗ: SUS (ANTI-WEIRD CONTENT) ---
    @commands.command(name="sus")
    async def call_out_sus(self, ctx, target: discord.Member = None):
        
        # 1. Ελέγχουμε αν η εντολή γράφτηκε ως "Reply" σε κάποιο μήνυμα
        replied_msg = None
        if ctx.message.reference and ctx.message.reference.message_id:
            try:
                replied_msg = await ctx.channel.fetch_message(ctx.message.reference.message_id)
                target = replied_msg.author # Ο στόχος γίνεται αυτόματα αυτός που έγραψε το περίεργο μήνυμα!
            except discord.NotFound:
                pass

        # 2. Αν δεν υπάρχει ούτε reply ούτε @tag, βγάζουμε σφάλμα
        if not target:
            await ctx.send("❌ Πρέπει να κάνεις **reply** ή tag κάποιον")
            return

        # 3. Λίστα με μηνύματα
        sus_messages = [
            f"🚨 Alert! The content posted by **{target.display_name}** has exceeded acceptable Cringe levels.",
            f"📸 Caught in 4K, **{target.display_name}**! Your digital footprint is ruined.",
            f"🛑 Someone take the keyboard away from **{target.display_name}**, please.",
            f"🤨 **{target.display_name}**, what exactly are our eyes witnessing right now?",
            f"🚓 Internet Police? Yes, **{target.display_name}** struck again."
        ]
        
        chosen_message = random.choice(sus_messages)
        sus_gif = "https://tenor.com/view/rock-one-eyebrow-raised-rock-staring-the-rock-gif-22113367"
        
        # 4. Στέλνουμε πρώτα το κείμενο (σαν reply αν υπάρχει)
        if replied_msg:
            await ctx.send(chosen_message, reference=replied_msg)
        else:
            await ctx.send(chosen_message)
            
        # 5. Στέλνουμε το GIF σε 2ο μήνυμα για να είναι καθαρό
        await ctx.send(sus_gif)
            
    # --- ΕΝΤΟΛΗ: VOID (ENHANCED TORTURE EDITION + ANTI-SPAM) ---
    @commands.command(name="void")
    async def send_to_void(self, ctx, target: discord.Member):
        
        # --- ANTI-SPAM LOCK ---
        # Ελέγχουμε αν το Void λειτουργεί ήδη
        if getattr(self, 'void_active', False):
            await ctx.send("⏳ **The Void is currently occupied!**")
            return
            
        # Κλειδώνουμε την εντολή για να μην μπει άλλος
        self.void_active = True 

        try:
            # IDs των ΡΟΛΩΝ
            ALLOWED_ROLE_IDS = [802082482320703489]
            
            # IDs συγκεκριμένων ΧΡΗΣΤΩΝ
            ALLOWED_USER_IDS = [994930770542084227, 225171492734894080]

            # Ελέγχει αν ο χρήστης έχει τον Ρόλο ή αν το User ID του είναι στη λίστα
            has_role_perm = any(role.id in ALLOWED_ROLE_IDS for role in ctx.author.roles)
            has_user_perm = ctx.author.id in ALLOWED_USER_IDS

            # Αν δεν έχει τίποτα από τα δύο τρώει πόρτα
            if not (has_role_perm or has_user_perm):
                await ctx.send("❌ Δεν έχεις την εξουσιοδότηση της Ιεράς Εξέτασης για να ανοίξεις το Void!")
                return

            # Έλεγχος στόχου (Ασυλία)
            if target.id in [522869870178729985, 1503484130560839772]: 
                await ctx.reply("https://tenor.com/view/nuh-uh-nuh-uh-scout-tf2-gif-12750436057634665505")
                return

            VOID_THREAD_ID = 1512544435508871208  
            
            try:
                thread = await self.bot.fetch_channel(VOID_THREAD_ID)
            except discord.NotFound:
                await ctx.send("❌ Error: Δεν βρέθηκε το Void Thread! Έλεγξε το ID.")
                return

            await ctx.send(f"⚠️ Ο **{ctx.author.display_name}** άνοιξε την πύλη!\nΟ **{target.display_name}** ρίχνεται στο Void για να μείνει μόνος με τους Custodes...<:Custode:1439332561468920132>\n-# 17.5 Seconds")

            try:
                # 1. Προσθήκη στο Thread
                await thread.add_user(target)
                
                # 3. Τα GIFs
                custodes_gifs = [
                    "https://tenor.com/view/40k-warhammer-tasty-rainbow-sons-gaming-gif-17304578",
                    "https://tenor.com/view/tts-custodes-pillar-men-gif-15519847",
                    "https://tenor.com/view/oh-no-40k-40k-tts-tts-if-the-emperor-had-a-text-to-speech-device-gif-25047215",
                    "https://tenor.com/view/emperor-text-to-speech-custodes-erogenous-metaphors-gif-27361743",
                    "https://tenor.com/view/garnoludek-tts-wh40k-gif-20988900"
                ]
                
                # 4. Τα διαφορετικά μηνύματα
                annoying_phrases = [
                    "**RENEW YOUR OATH TO THE EMPEROR!**",
                    "**DO NOT HIDE, HERETIC!**",
                    "**HEAR THE HYMNS OF THE CUSTODES!**",
                    "**REPENT! REPENT! REPENT!**",
                    "**YOU CANNOT ESCAPE THEIR WRATH!**"
                ]
                
                # 5. Η Λούπα
                for i in range(len(custodes_gifs)):
                    # Κύριο μήνυμα με ping και GIF
                    await thread.send(f"# <@{target.id}> {annoying_phrases[i]}\n[!]({custodes_gifs[i]}) <:Hammer:1416864558869516423>")
                    await asyncio.sleep(2.5)
                    
                    # Γρήγορο ping ενδιάμεσα για έξτρα notification sound!
                    await thread.send(f"Wake up <@{target.id}>!")
                    await asyncio.sleep(0.5) 
                    
                await asyncio.sleep(2.5)
                    
                # 6. Αφαίρεση του Χρήστη
                try:
                    await thread.remove_user(target)
                except discord.Forbidden:
                    pass
                    
                # 7. Εκκαθάριση - Όριο 15 μηνύματα
                try:
                    await thread.purge(limit=15)
                except discord.Forbidden:
                    pass
                    
                await ctx.send(f"--> Ο **{target.display_name}** επέστρεψε από το Void. Ελπίζουμε να πήρε το μάθημά του. <:Troll:1416864472932421782>")
                
            except discord.errors.Forbidden:
                await ctx.send("❌ Error: Το bot απέτυχε να βάλει τον παίκτη στο Thread.")
                
        finally:
            # RELEASE LOCK
            self.void_active = False

async def setup(bot):
    await bot.add_cog(FunCommands(bot))