"""
╔══════════════════════════════════════════════════════════╗
║       BOT TELEGRAM - HORAIRES SALAT                      ║
║       Masjid Errahma - Villeurbanne                      ║
╚══════════════════════════════════════════════════════════╝

INSTALLATION (une seule fois) :
  pip install python-telegram-bot requests pytz

LANCEMENT :
  python mawaqit_telegram_bot.py
"""

import requests
import json
import re
from datetime import datetime
import pytz

from telegram import Update, BotCommand
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

TELEGRAM_TOKEN = "8781376999:AAEyHgshmn_OSBFXU2G5B0TE78NON4ExN18"
MOSQUE_SLUG   = "masjid-errahma-villeurbanne"
TIMEZONE      = "Europe/Paris"

# L'API JSON publique de Mawaqit
API_URL = f"https://mawaqit.net/api/2.0/mosque/{MOSQUE_SLUG}/prayer-times"

LABELS = [
    "🌙 Fajr",
    "🌤 Dhuhr",
    "🌇 Asr",
    "🌆 Maghrib",
    "🌃 Isha",
]


def get_today_prayers():
    """
    Appelle l'API JSON Mawaqit et retourne (mosque_name, [(label, heure), ...]).
    L'API retourne un objet avec :
      - name       : nom de la mosquée
      - times      : liste des horaires du jour [fajr, shurouq, dhuhr, asr, maghrib, isha]
      - jumua      : heure du vendredi (optionnel)
    """
    headers = {
        "Accept": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
        "X-Requested-With": "XMLHttpRequest",
    }

    # Essai 1 : API v2
    resp = requests.get(API_URL, headers=headers, timeout=15)

    if resp.status_code != 200:
        # Essai 2 : page HTML avec extraction JSON embarqué
        resp2 = requests.get(
            f"https://mawaqit.net/fr/{MOSQUE_SLUG}",
            headers={**headers, "Accept": "text/html"},
            timeout=15
        )
        resp2.raise_for_status()
        html = resp2.text

        # Chercher toutes les données JSON dans la page
        # Mawaqit intègre les horaires dans une variable JS
        match = re.search(
            r'"times"\s*:\s*(\[\[.*?\]\])',
            html, re.DOTALL
        )
        if match:
            all_times = json.loads(match.group(1))
            tz = pytz.timezone(TIMEZONE)
            day_idx = datetime.now(tz).day - 1
            today_times = all_times[day_idx]
        else:
            # Chercher le tableau simple
            match = re.search(
                r'"times"\s*:\s*(\[(?:"[^"]*",?\s*)+\])',
                html
            )
            if match:
                today_times = json.loads(match.group(1))
            else:
                raise ValueError(
                    "Impossible de trouver les horaires.\n"
                    "Vérifiez que la mosquée existe sur mawaqit.net"
                )

        # Nom de la mosquée
        name_match = re.search(r'"name"\s*:\s*"([^"]+)"', html)
        mosque_name = name_match.group(1) if name_match else "Masjid Errahma"

    else:
        data = resp.json()
        tz = pytz.timezone(TIMEZONE)
        today = datetime.now(tz)

        times_raw = data.get("times", [])
        if not times_raw:
            raise ValueError("Aucun horaire dans la réponse API.")

        # Format mensuel ou journalier
        if isinstance(times_raw[0], list):
            today_times = times_raw[today.day - 1]
        else:
            today_times = times_raw

        mosque_name = data.get("name", "Masjid Errahma")

    # Construire la liste (label, heure)
    prayers = []
    for i, t in enumerate(today_times):
        t = str(t).strip()
        if t and ":" in t and len(t) <= 5:
            label = LABELS[i] if i < len(LABELS) else f"Prière {i+1}"
            prayers.append((label, t))

    if not prayers:
        raise ValueError(f"Aucun horaire valide trouvé. Données reçues : {today_times}")

    return mosque_name, prayers


def format_all_times(mosque_name, prayers):
    tz = pytz.timezone(TIMEZONE)
    now = datetime.now(tz)
    date_str = now.strftime("%A %d %B %Y").capitalize()

    lines = [
        f"🕌 *{mosque_name}*",
        f"📅 {date_str}",
        "━━━━━━━━━━━━━━━━━━━",
    ]

    next_found = False
    for label, t in prayers:
        try:
            h, m = map(int, t.split(":"))
            prayer_dt = now.replace(hour=h, minute=m, second=0, microsecond=0)
            if prayer_dt > now and not next_found:
                lines.append(f"▶️ {label} : *{t}*  ← prochaine")
                next_found = True
            else:
                lines.append(f"    {label} : {t}")
        except Exception:
            lines.append(f"    {label} : {t}")

    lines.append("━━━━━━━━━━━━━━━━━━━")
    lines.append(f"🔄 Actualisé à {now.strftime('%H:%M')}")
    return "\n".join(lines)


def find_next(prayers):
    tz = pytz.timezone(TIMEZONE)
    now = datetime.now(tz)
    for label, t in prayers:
        try:
            h, m = map(int, t.split(":"))
            prayer_dt = now.replace(hour=h, minute=m, second=0, microsecond=0)
            if prayer_dt > now:
                diff = int((prayer_dt - now).total_seconds() // 60)
                return label, t, diff // 60, diff % 60
        except Exception:
            continue
    return None, None, None, None


# ─────────────── Commandes Telegram ───────────────

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🌙 *Assalamu Alaykoum !*\n\n"
        "Horaires de prière — *Masjid Errahma Villeurbanne*\n\n"
        "• /horaires — Tous les horaires du jour\n"
        "• /prochaine — Prochaine prière\n"
        "• /debug — Diagnostic\n",
        parse_mode="Markdown"
    )


async def cmd_horaires(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("⏳ Récupération des horaires...")
    try:
        mosque_name, prayers = get_today_prayers()
        await update.message.reply_text(
            format_all_times(mosque_name, prayers),
            parse_mode="Markdown"
        )
    except Exception as e:
        await update.message.reply_text(f"❌ Erreur : {e}")


async def cmd_prochaine(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("⏳ Recherche...")
    try:
        mosque_name, prayers = get_today_prayers()
        label, heure, heures, minutes = find_next(prayers)
        if label:
            await update.message.reply_text(
                f"⏰ *Prochaine prière*\n\n"
                f"🕌 {mosque_name}\n\n"
                f"{label}\n"
                f"🕐 *{heure}*\n"
                f"⏳ Dans *{heures}h {minutes:02d}min*",
                parse_mode="Markdown"
            )
        else:
            await update.message.reply_text(
                "✅ Toutes les prières du jour sont passées.\nQue Dieu les accepte ! 🤲"
            )
    except Exception as e:
        await update.message.reply_text(f"❌ Erreur : {e}")


async def cmd_debug(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🔍 Analyse en cours...")
    try:
        mosque_name, prayers = get_today_prayers()
        lines = [f"✅ *{mosque_name}*\n", "Horaires reçus :"]
        for i, (label, t) in enumerate(prayers):
            lines.append(f"  {i} → {label} : `{t}`")
        await update.message.reply_text("\n".join(lines), parse_mode="Markdown")
    except Exception as e:
        await update.message.reply_text(f"❌ Erreur debug : {e}")


async def post_init(app):
    await app.bot.set_my_commands([
        BotCommand("horaires", "Horaires du salat du jour"),
        BotCommand("prochaine", "Prochaine prière"),
        BotCommand("debug", "Diagnostic"),
        BotCommand("start", "Démarrer"),
    ])


def main():
    print("\n" + "=" * 50)
    print("  ✅  Bot Masjid Errahma démarré !")
    print("  ⛔  Ctrl+C pour arrêter")
    print("=" * 50 + "\n")

    app = ApplicationBuilder().token(TELEGRAM_TOKEN).post_init(post_init).build()
    app.add_handler(CommandHandler("start",     cmd_start))
    app.add_handler(CommandHandler("horaires",  cmd_horaires))
    app.add_handler(CommandHandler("prochaine", cmd_prochaine))
    app.add_handler(CommandHandler("debug",     cmd_debug))
    app.run_polling()


if __name__ == "__main__":
    main()