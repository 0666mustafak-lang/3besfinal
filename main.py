import asyncio
import random
import string
import re
import os
from telethon import TelegramClient, events, Button
from telethon.errors import SessionPasswordNeededError

API_ID = int(os.environ["API_ID"])
API_HASH = os.environ["API_HASH"]
BOT_TOKEN = os.environ["BOT_TOKEN"]

bot = TelegramClient("bot", API_ID, API_HASH).start(bot_token=BOT_TOKEN)
state = {}

def rnd_name():
    return ''.join(random.choices(string.ascii_letters + string.digits, k=10)) + ".mp4"

def clean_caption(txt):
    return re.sub(r'@\w+|https?://\S+', '', txt or '')

@bot.on(events.NewMessage(pattern="/start"))
async def start(event):
    uid = event.sender_id
    state[uid] = {
        "step": "phone",
        "phone": None,
        "phone_code_hash": None,
        "tmp": None,
        "client": None,
        "mode": None,
        "send_mode": None,
        "link": None,
        "delay": 0,
        "batch": 0,
        "limit": None,
        "running": False,
        "sent": 0,
        "total": 0,
        "status": None
    }
    await event.respond("📱 أرسل رقم الهاتف مع المفتاح الدولي")

@bot.on(events.NewMessage)
async def flow(event):
    uid = event.sender_id
    if uid not in state:
        return
    s = state[uid]
    txt = (event.text or "").strip()

    if s["step"] == "phone":
        s["phone"] = txt
        c = TelegramClient(f"s_{uid}", API_ID, API_HASH)
        await c.connect()
        sent = await c.send_code_request(txt)
        s["phone_code_hash"] = sent.phone_code_hash
        s["tmp"] = c
        s["step"] = "code"
        await event.respond("🔑 أرسل كود التحقق")

    elif s["step"] == "code":
        try:
            await s["tmp"].sign_in(
                phone=s["phone"],
                code=txt,
                phone_code_hash=s["phone_code_hash"]
            )
        except SessionPasswordNeededError:
            s["step"] = "2fa"
            await event.respond("🔐 أرسل رمز 2FA")
            return
        s["client"] = s["tmp"]
        s["step"] = "mode"
        await choose_mode(event)

    elif s["step"] == "2fa":
        await s["tmp"].sign_in(password=txt)
        s["client"] = s["tmp"]
        s["step"] = "mode"
        await choose_mode(event)

    elif s["step"] == "limit":
        s["limit"] = int(txt)
        s["step"] = "link"
        await event.respond("🔗 أرسل رابط القناة أو الكروب")

    elif s["step"] == "link":
        s["link"] = txt
        s["running"] = True
        s["sent"] = 0
        s["status"] = await event.respond(
            "🚀 بدء العملية...",
            buttons=[[Button.inline("⏸️ إيقاف", b"stop")]]
        )
        asyncio.create_task(run(s))

async def choose_mode(event):
    await event.respond(
        "اختر العملية:",
        buttons=[
            [Button.inline("📤 نقل للكروبات أو القنوات", b"transfer")],
            [Button.inline("🕵️‍♂️ سرقة للرسائل المحفوظة", b"steal")]
        ]
    )

async def choose_send_mode(event):
    await event.edit(
        "🕵️‍♂️ اختر طريقة السرقة:",
        buttons=[
            [Button.inline("⚡ إرسال دفعة", b"fast")],
            [Button.inline("🛡️ إرسال آمن", b"safe")],
            [Button.inline("📦 تجميع 100 ثم إرسال", b"batch")],
            [Button.inline("📦 تجميع كل المقاطع ثم إرسال", b"all")],
            [Button.inline("🔢 تحديد عدد المقاطع", b"limit")]
        ]
    )

@bot.on(events.CallbackQuery)
async def cb(event):
    uid = event.sender_id
    s = state.get(uid)
    if not s:
        return

    if event.data == b"stop":
        s["running"] = False
        await event.edit("⏹️ تم إيقاف العملية")
        return

    if event.data == b"transfer":
        s["mode"] = "transfer"
        s["step"] = "link"
        await event.edit("📤 نقل\n🔗 أرسل الرابط")
        return

    if event.data == b"steal":
        s["mode"] = "steal"
        s["step"] = "send_mode"
        await choose_send_mode(event)
        return

    if s["mode"] == "steal":
        if event.data == b"fast":
            s["send_mode"] = "fast"
            s["delay"] = 0
            s["step"] = "link"
            await event.edit("⚡ إرسال دفعة\n🔗 أرسل الرابط")
            return

        if event.data == b"safe":
            s["send_mode"] = "safe"
            s["delay"] = 1
            s["step"] = "link"
            await event.edit("🛡️ إرسال آمن\n🔗 أرسل الرابط")
            return

        if event.data == b"batch":
            s["send_mode"] = "batch"
            s["batch"] = 100
            s["delay"] = 2
            s["step"] = "link"
            await event.edit("📦 تجميع 100\n🔗 أرسل الرابط")
            return

        if event.data == b"all":
            s["send_mode"] = "all"
            s["delay"] = 0
            s["step"] = "link"
            await event.edit("📦 تجميع الكل\n🔗 أرسل الرابط")
            return

        if event.data == b"limit":
            s["send_mode"] = "limit"
            s["step"] = "limit"
            await event.edit("🔢 أرسل عدد المقاطع")
            return

async def run(s):
    c = s["client"]

    if s["mode"] == "steal":
        src = await c.get_entity(s["link"])
        dst = await c.get_entity("me")

        if s["send_mode"] == "all":
            videos = []
            async for m in c.iter_messages(src):
                if not s["running"]:
                    return
                if m.video:
                    videos.append(m)

            s["total"] = len(videos)
            for m in videos:
                if not s["running"]:
                    break
                await c.send_file(dst, m.video, caption=clean_caption(m.text), file_name=rnd_name())
                s["sent"] += 1
                await s["status"].edit(
                    f"📊 {s['sent']} / {s['total']}",
                    buttons=[[Button.inline("⏸️ إيقاف", b"stop")]]
                )
            return

        sent_batch = 0
        async for m in c.iter_messages(src):
            if not s["running"]:
                break
            if not m.video:
                continue

            await c.send_file(dst, m.video, caption=clean_caption(m.text), file_name=rnd_name())
            s["sent"] += 1
            sent_batch += 1

            if s["limit"] and s["sent"] >= s["limit"]:
                break

            await s["status"].edit(
                f"📊 {s['sent']}",
                buttons=[[Button.inline("⏸️ إيقاف", b"stop")]]
            )

            if s["send_mode"] == "batch" and sent_batch >= s["batch"]:
                sent_batch = 0
                await asyncio.sleep(s["delay"])
            elif s["delay"] > 0:
                await asyncio.sleep(s["delay"])

    else:
        src = await c.get_entity("me")
        dst = await c.get_entity(s["link"])
        async for m in c.iter_messages(src):
            if not s["running"]:
                break
            if not m.video:
                continue
            await c.send_file(dst, m.video, caption=clean_caption(m.text), file_name=rnd_name())
            s["sent"] += 1
            await s["status"].edit(
                f"📊 {s['sent']}",
                buttons=[[Button.inline("⏸️ إيقاف", b"stop")]]
            )

bot.run_until_disconnected()
