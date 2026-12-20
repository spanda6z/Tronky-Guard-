import random
import re
from datetime import datetime, timezone, timedelta
from aiogram import Router, F, Bot
from aiogram.filters import Command, CommandObject
from aiogram.types import Message, ChatMemberUpdated, CallbackQuery, ChatPermissions, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.exceptions import TelegramBadRequest
from .config import settings
from . import db
from .security import *

router = Router()
pending = {}

def target(m, cmd):
    if m.reply_to_message and m.reply_to_message.from_user:
        return m.reply_to_message.from_user.id
    a = (cmd.args or "").split()
    return int(a[0]) if a and a[0].isdigit() else None

async def admin(m):
    if not m.from_user or not is_admin(m.from_user.id):
        await m.answer("⛔ Admin-only command.")
        return False
    return True

@router.message(Command("start"))
async def start(m):
    await m.answer("🫏 <b>TRONKEY GUARDIAN</b> — THE STABLE IS PROTECTED. Use /help.")

@router.message(Command("help"))
async def help_(m):
    await m.answer("<b>Guardian commands</b>\n/rules /links /contract /status /report\nAdmin: /warn /mute /ban /unban /lockdown /unlock /guardianstats\nOwner: /setcontract /setlinks\nGuardian never asks for seed phrases or private keys.")

@router.message(Command("rules"))
async def rules(m):
    await m.answer("🫏 <b>THE RIDERS RULES</b>\n1. No spam or raids.\n2. No fake admins or phishing.\n3. Never share seed phrases.\n4. Respect members.\n5. Verify token details only through official channels.")

@router.message(Command("links"))
async def links(m):
    site = await db.get_setting("website", "Not configured")
    x = await db.get_setting("x", "Not configured")
    tg = await db.get_setting("telegram", "Not configured")
    await m.answer(f"<b>OFFICIAL LINKS</b>\nWebsite: {site}\nX: {x}\nTelegram: {tg}", disable_web_page_preview=True)

@router.message(Command("contract"))
async def contract(m):
    a = await db.get_setting("contract", settings.official_contract or "")
    if not a:
        return await m.answer("⚠️ Official TRONKEY contract is not configured. Ignore addresses sent by DMs.")
    v = await verify_solana_mint(a)
    if not v["ok"]:
        return await m.answer("⚠️ RPC lookup failed: " + v["error"])
    await m.answer(f"<b>CONFIGURED ADDRESS</b>\n<code>{a}</code>\nInitialized: {v['initialized']}\nDecimals: {v['decimals']}\nMint authority present: {v['mint_authority_present']}\nFreeze authority present: {v['freeze_authority_present']}\nRPC lookup does not prove project ownership.")

@router.message(Command("status"))
async def status(m):
    await m.answer(f"🛡️ GUARDIAN: {'RAID ALERT' if lockdown_active(m.chat.id) else 'NORMAL'}\nAnti-spam active · Link screening active · CAPTCHA {'on' if settings.captcha_enabled else 'off'}")

@router.message(Command("report"))
async def report(m):
    if not m.reply_to_message or not m.reply_to_message.from_user:
        return await m.answer("Reply to a suspicious message with /report.")
    async with db.pool().acquire() as c:
        r = await c.fetchrow(
            "INSERT INTO reports(reporter_id,target_id,message_id,reason) VALUES($1,$2,$3,$4) RETURNING id",
            m.from_user.id, m.reply_to_message.from_user.id, m.reply_to_message.message_id,
            (m.text or "").partition(" ")[2][:300] or "No reason"
        )
    await m.answer(f"✅ Report #{r['id']} sent to moderators.")

@router.message(Command("warn"))
async def warn(m, cmd: CommandObject):
    if not await admin(m): return
    uid = target(m, cmd)
    if not uid: return await m.answer("Reply to a member or /warn USER_ID reason")
    async with db.pool().acquire() as c:
        r = await c.fetchrow("INSERT INTO members(user_id) VALUES($1) ON CONFLICT(user_id) DO UPDATE SET warnings=members.warnings+1 RETURNING warnings", uid)
    await db.log_action(m.from_user.id, uid, "warn", cmd.args or "")
    await m.answer(f"⚠️ User {uid} warned. Total: {r['warnings']}")

@router.message(Command("mute"))
async def mute(m, cmd: CommandObject, bot: Bot):
    if not await admin(m): return
    uid = target(m, cmd)
    if not uid: return await m.answer("Reply to a member or /mute USER_ID [minutes]")
    a = (cmd.args or "").split()
    mins = int(a[1]) if len(a) > 1 and a[1].isdigit() else 30
    mins = max(1, min(mins, 10080))
    try:
        await bot.restrict_chat_member(m.chat.id, uid, permissions=ChatPermissions(can_send_messages=False), until_date=datetime.now(timezone.utc) + timedelta(minutes=mins))
        await db.log_action(m.from_user.id, uid, "mute", str(mins))
        await m.answer(f"🔇 User {uid} muted for {mins} minutes.")
    except TelegramBadRequest as e:
        await m.answer(f"Could not mute: {e.message}")

@router.message(Command("ban"))
async def ban(m, cmd: CommandObject, bot: Bot):
    if not await admin(m): return
    uid = target(m, cmd)
    if not uid: return await m.answer("Reply to a member or /ban USER_ID")
    await bot.ban_chat_member(m.chat.id, uid)
    await db.log_action(m.from_user.id, uid, "ban")
    await m.answer(f"⛔ User {uid} banned.")

@router.message(Command("unban"))
async def unban(m, cmd: CommandObject, bot: Bot):
    if not await admin(m): return
    a = (cmd.args or "").split()
    if not a or not a[0].isdigit(): return await m.answer("Usage: /unban USER_ID")
    uid = int(a[0])
    await bot.unban_chat_member(m.chat.id, uid, only_if_banned=True)
    await db.log_action(m.from_user.id, uid, "unban")
    await m.answer("✅ Unbanned.")

@router.message(Command("lockdown"))
async def lock(m):
    if await admin(m):
        set_lockdown(m.chat.id, settings.raid_lockdown_seconds)
        await m.answer("🚨 RAID ALERT ENABLED. Admins: review recent joins.")

@router.message(Command("unlock"))
async def unlock(m):
    if await admin(m):
        set_lockdown(m.chat.id, 0)
        await m.answer("🟢 Alert timer cleared.")

@router.message(Command("guardianstats"))
async def stats(m):
    if not await admin(m): return
    async with db.pool().acquire() as c:
        n = await c.fetchval("SELECT count(*) FROM members")
        w = await c.fetchval("SELECT count(*) FROM moderation_log WHERE action='warn'")
        b = await c.fetchval("SELECT count(*) FROM moderation_log WHERE action='ban'")
        r = await c.fetchval("SELECT count(*) FROM reports WHERE status='open'")
    await m.answer(f"🛡️ STABLE REPORT\nMembers tracked: {n}\nWarnings: {w}\nBans: {b}\nOpen reports: {r}")

@router.message(Command("setcontract"))
async def setcontract(m, cmd: CommandObject):
    if not m.from_user or m.from_user.id != settings.owner_id:
        return await m.answer("⛔ Owner-only.")
    a = (cmd.args or "").strip()
    if not re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{32,44}", a):
        return await m.answer("Invalid Solana address format.")
    v = await verify_solana_mint(a)
    if not v["ok"]:
        return await m.answer("RPC could not verify mint account; no change made.")
    await db.set_setting("contract", a)
    await m.answer("Address saved after RPC account check. Independently confirm it is the genuine TRONKEY mint.")

@router.message(Command("setlinks"))
async def setlinks(m, cmd: CommandObject):
    if not m.from_user or m.from_user.id != settings.owner_id:
        return await m.answer("⛔ Owner-only.")
    pairs = re.findall(r"(website|x|telegram)=(https?://\\S+)", cmd.args or "")
    if not pairs:
        return await m.answer("Usage: /setlinks website=https://... x=https://... telegram=https://...")
    for k, v in pairs:
        await db.set_setting(k, v.rstrip(".,"))
    await m.answer("✅ Official links saved.")

@router.chat_member()
async def joined(e: ChatMemberUpdated, bot: Bot):
    if e.old_chat_member.status not in ("left", "kicked") or e.new_chat_member.status not in ("member", "restricted"):
        return
    u = e.new_chat_member.user
    async with db.pool().acquire() as c:
        await c.execute("INSERT INTO members(user_id,username,first_name) VALUES($1,$2,$3) ON CONFLICT(user_id) DO UPDATE SET username=EXCLUDED.username,first_name=EXCLUDED.first_name", u.id, u.username, u.first_name)
    if register_join(e.chat.id):
        set_lockdown(e.chat.id, settings.raid_lockdown_seconds)
        await bot.send_message(e.chat.id, "🚨 <b>RAID SHIELD</b> — unusual joining burst detected. Admins, review recent joins.")
    if settings.captcha_enabled and u.id not in settings.admins:
        await bot.restrict_chat_member(e.chat.id, u.id, permissions=ChatPermissions(can_send_messages=False))
        answer = random.randrange(4)
        pending[u.id] = (e.chat.id, answer)
        icons = ["🐴", "🫏", "🐎", "🦓"]
        choices = sorted(set([answer, (answer + 1) % 4, (answer + 2) % 4]))
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=icons[i], callback_data=f"cap:{u.id}:{i}") for i in choices]])
        await bot.send_message(e.chat.id, f"🫏 Welcome {u.mention_html()}! Tap the donkey to verify.", reply_markup=kb)
    else:
        await bot.send_message(e.chat.id, f"🫏 Welcome to THE RIDERS, {u.first_name}! The Stable is protected.")

@router.callback_query(F.data.startswith("cap:"))
async def captcha(q: CallbackQuery, bot: Bot):
    _, uid, ch = q.data.split(":")
    uid, ch = int(uid), int(ch)
    if q.from_user.id != uid:
        return await q.answer("This challenge belongs to another member.", show_alert=True)
    p = pending.get(uid)
    if not p:
        return await q.answer("Challenge expired or completed.", show_alert=True)
    if ch != p[1]:
        return await q.answer("Not quite. Try again.", show_alert=True)
    await bot.restrict_chat_member(p[0], uid, permissions=ChatPermissions(can_send_messages=True, can_send_audios=True, can_send_documents=True, can_send_photos=True, can_send_videos=True, can_send_video_notes=True, can_send_voice_notes=True, can_send_polls=True, can_send_other_messages=True, can_add_web_page_previews=True))
    async with db.pool().acquire() as c:
        await c.execute("UPDATE members SET verified=TRUE WHERE user_id=$1", uid)
    pending.pop(uid, None)
    await q.message.edit_text("✅ Rider verified. Welcome to the Stable!")
    await q.answer("Verified!")

@router.message()
async def guard(m: Message, bot: Bot):
    if not m.from_user or m.from_user.is_bot or m.chat.type not in ("group", "supergroup"):
        return
    # Never moderate messages sent by configured admins or Telegram group admins.
    if is_admin(m.from_user.id):
        return
    try:
        member = await bot.get_chat_member(m.chat.id, m.from_user.id)
        if member.status in ("administrator", "creator"):
            return
    except Exception:
        # Fail closed for moderation: if Telegram admin status cannot be checked,
        # leave the message untouched rather than risk deleting an admin message.
        return
    if settings.captcha_enabled and m.from_user.id in pending:
        try: await m.delete()
        except Exception: pass
        return
    text = m.text or m.caption or ""
    ok, reason = check_rate(m.from_user.id, text)
    if not ok:
        try:
            await m.delete()
            await bot.restrict_chat_member(m.chat.id, m.from_user.id, permissions=ChatPermissions(can_send_messages=False), until_date=datetime.now(timezone.utc) + timedelta(seconds=60))
            await db.log_action(None, m.from_user.id, "auto_restrict", reason)
        except Exception:
            pass
        return
    bad = [u for u in urls_in(text) if not host_allowed(u)]
    addresses = BASE58_RE.findall(text)
    official = await db.get_setting("contract", settings.official_contract or "")
    if bad or any(a != official for a in addresses):
        try: await m.delete()
        except Exception: pass
        await db.log_action(None, m.from_user.id, "auto_delete", "unapproved link or unverified contract")
        try:
            await m.answer(f"⚠️ {m.from_user.mention_html()}, Guardian removed an unapproved link or unverified contract address.")
        except Exception:
            pass
