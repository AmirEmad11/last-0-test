# bot.py - كامل ونهائي
# هذا الكود يجمع بين مهام النشر في القناة والترحيب بالأعضاء الجدد.
# Requirements: telethon
# تأكد من وجود الصور: apple1.jpg, apple2.jpg, apple3.jpg في نفس مجلد السكربت.

try:
    import telethonpatch  # اختياري لبعض البيئات
except Exception:
    pass

import os
import json
import asyncio
import logging
import random
import time
from datetime import datetime
import pytz
from typing import List, Optional, Dict
from telethon import TelegramClient, events
from telethon.errors import FloodWaitError
from telethon.tl.functions.messages import HideAllChatJoinRequestsRequest
from telethon.tl.types import UpdatePendingJoinRequests

# ---------------- logging ----------------
logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("bot")

# ---------------- قراءة الإعدادات من البيئة ----------------
API_ID = 21943267
API_HASH = "d120be656f0dbe54a4ed369e70c2319b"
PHONE = "+201014367365"
BOT_TOKEN = "8490075730:AAEFxCtWP8TJRLhTx4oXWD8TmC_XRejlkIk"
CHANNEL_IDENTIFIER = -1001672479948
TIMEZONE = pytz.timezone('Africa/Cairo')

if not API_ID or not API_HASH:
    log.critical("Missing TELEGRAM_API_ID or TELEGRAM_API_HASH in environment.")
    raise SystemExit("Set TELEGRAM_API_ID and TELEGRAM_API_HASH first.")

if not CHANNEL_IDENTIFIER:
    log.critical("Missing TELEGRAM_CHANNEL environment variable. Set it to channel ID (-100...) or @username.")
    raise SystemExit("Set TELEGRAM_CHANNEL first (channel ID or @username).")

# ---------------- resources & state ----------------
APPLE_GAME_PHOTOS = ["apple1.jpg", "apple2.jpg", "apple3.jpg"]
PLAN_ONE_IMAGES = ["https://i.ibb.co/rfZ91BK2/6.jpg", "https://i.ibb.co/Ng2CHCgm/7.jpg"]
PLAN_TWO_IMAGES = ["https://i.ibb.co/whfSdLCX/8.jpg", "https://i.ibb.co/wFgCkrxp/9.jpg"]
PLAN_THREE_IMAGE = "https://i.ibb.co/hxDKTCwY/10.jpg"

STATE_FILE = "state.json"
DELAY_BETWEEN_MESSAGES = 3
last_apple_patterns = []

# ---------------- الرسائل ----------------
WELCOME_MSG = "السلام عليكم 👋\nجاهز تبدأ تشتغل معانا وتعمل فلوس؟ 💰"
SECOND_MSG = (
    "كل يوم بنزل إشارات للعبة 🍎Apple Of Fortune🍎 اللي بتساعد الناس يكسبوا بشكل "
    "ثابت أكتر من 5000 جنيه في اليوم. الموضوع بسيط جدًا: أنا بقولك تراهن فين، "
    "إنت بتكرر، وإنت بتكسب."
)
THIRD_MSG = """بص على نتايج عملائي 👆
الناس دي عمرها ما سمعت عن لعبة 🍎Apple Of Fortune🍎 قبل كده وماكانوش يعرفوا إن ممكن يكسبوا منها.
دلوقتي، بفضل إشاراتي، بيكسبوا 5000 جنيه في اليوم 💸
"""
FOURTH_MSG = """القواعد سهلة ✅

في الأول لازم تسجّل في الموقع بحساب جديد بالبرومو كود او الرمز الترويجي الخاص بينا New10

بعدها بتحط إيداع 190 جنيه، وبعدها بتستعمل إشاراتي الـ VIP عشان تكسب!

🚀 تابع قناتي وشوف بنفسك! 👇
https://t.me/+4HV7r58imh8yNGQ8

نصيبي هو 10% من أرباحك في الشهر!
خلينا نكون صريحين مع بعض 🤝😉
"""
PLAN_ONE_TEXT = """
✨ مش بس فخور باللي بعمله… كمان سعيد إني بشوف حياة ناس كتير بتتغير بفضل مجهودي 💸
أهم حاجة عندي أشوفك مطمّن، واثق، وعايش أحسن.
"""
PLAN_TWO_TEXT = """
💎 كل يوم بيوصلني رسائل من ناس حياتهم بدأت تتغير بفضل البوت:
💬 "يا أخويا، امبارح سحبت ٨٠٠٠ جنيه من غير أي مجهود."
"""
PLAN_THREE_TEXT = """
🔥 مش ببيع كورسات ومش بوعِد بمعجزات.
أنا بس بشارك الحاجة اللي فعلاً غيّرت حياتي.
"""
GAME_INTRO_TEXT = "🚨🚨 انتظر إشارة جديدة..."
GAME_CONGRATS_TEXT = "🎉 مبروك لكل من شارك وفاز معنا! انتظرونا في الإشارة القادمة..."

# ---------------- clients and state ----------------
SESSION_USER = f"session_user_{PHONE.replace('+','').replace(' ','')}" if PHONE else "session_user"
SESSION_BOT = "session_bot"
user_client = TelegramClient(SESSION_USER, API_ID, API_HASH)
bot_client = TelegramClient(SESSION_BOT, API_ID, API_HASH) if BOT_TOKEN else None
bot_started = False
message_host = None
user_target_channel = None

state = {"users_welcomed": [], "users_sent": []}
users_welcomed = set()
users_sent = set()
_user_locks: Dict[int, asyncio.Lock] = {}
_dialogs_cache = None
_dialogs_cache_updated_at = 0
_DIALOGS_CACHE_TTL = 3600

# ---------------- persistence ----------------
def load_state():
    global state, users_welcomed, users_sent
    try:
        if os.path.isfile(STATE_FILE):
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                state = json.load(f)
            users_welcomed = set(state.get("users_welcomed", []))
            users_sent = set(state.get("users_sent", []))
            log.info(f"Loaded state: welcomed={len(users_welcomed)}, sent={len(users_sent)}")
        else:
            log.info("No state file found; starting fresh.")
    except Exception as e:
        log.error(f"Failed loading state: {e}")
        state = {"users_welcomed": [], "users_sent": []}
        users_welcomed = set()
        users_sent = set()

def save_state():
    try:
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump({"users_welcomed": list(users_welcomed), "users_sent": list(users_sent)}, f, ensure_ascii=False, indent=2)
        log.debug("State saved.")
    except Exception as e:
        log.error(f"Failed saving state: {e}")

# ---------------- helpers ----------------
def get_user_lock(user_id: int) -> asyncio.Lock:
    if user_id not in _user_locks:
        _user_locks[user_id] = asyncio.Lock()
    return _user_locks[user_id]

async def safe_sleep(seconds: float):
    try:
        await asyncio.sleep(seconds)
    except asyncio.CancelledError:
        pass

def get_sender_client():
    if bot_client and bot_started:
        return bot_client
    return user_client

async def safe_get_entity(client, entity_id, retries=3, delay=1.0):
    for i in range(retries):
        try:
            return await client.get_entity(entity_id)
        except Exception as e:
            log.warning(f"Attempt {i+1} to get entity {entity_id} failed: {e}")
            await safe_sleep(delay)
    return None

# ---------------- senders ----------------
async def send_text_safe(sender: TelegramClient, peer: int, text: str, parse_mode: Optional[str] = "md") -> bool:
    for attempt in range(4):
        try:
            await sender.send_message(peer, text, parse_mode=parse_mode)
            return True
        except FloodWaitError as fe:
            log.warning(f"FloodWait {fe.seconds}s sending text to {peer}")
            await asyncio.sleep(fe.seconds + 1)
        except Exception as e:
            log.error(f"Attempt {attempt+1} failed sending text to {peer}: {e}")
            await asyncio.sleep(2)
    return False

async def upload_photos_with_fallback(sender: TelegramClient, photos_list: List[str]) -> List:
    uploaded = []
    for p in photos_list:
        try:
            is_url = p.startswith("http")
            up = await sender.upload_file(p, file_name=os.path.basename(p) if not is_url else None)
            uploaded.append(up)
        except FloodWaitError as fe:
            log.warning(f"FloodWait while uploading {p}: wait {fe.seconds}s")
            await safe_sleep(fe.seconds + 1)
        except Exception as e:
            log.error(f"Error uploading {p}: {e}")
    return uploaded

async def send_photos_with_caption(sender: TelegramClient, peer: int, images: List[str], caption: str) -> bool:
    try:
        uploaded_files = await upload_photos_with_fallback(sender, images)
        if not uploaded_files:
            log.error(f"Failed to upload any images for sending to {peer}.")
            return False
        await sender.send_file(peer, file=uploaded_files, caption=caption)
        log.info(f"Sent album to {peer}")
        return True
    except FloodWaitError as fe:
        log.warning(f"FloodWait sending album: wait {fe.seconds}s")
        await asyncio.sleep(fe.seconds + 1)
        return False
    except Exception as e:
        log.error(f"Error sending album to {peer}: {e}")
        return False

async def send_photo_with_caption(sender: TelegramClient, peer: int, image: str, caption: str) -> bool:
    try:
        uploaded_file = await upload_photos_with_fallback(sender, [image])
        if not uploaded_file:
            log.error(f"Failed to upload image for sending to {peer}.")
            return False
        await sender.send_file(peer, file=uploaded_file[0], caption=caption)
        log.info(f"Sent single photo to {peer}")
        return True
    except FloodWaitError as fe:
        log.warning(f"FloodWait sending photo: wait {fe.seconds}s")
        await asyncio.sleep(fe.seconds + 1)
        return False
    except Exception as e:
        log.error(f"Error sending photo to {peer}: {e}")
        return False

# ---------------- Channel Posting Logic ----------------
async def send_apple_game():
    try:
        rows, columns = 10, 5
        base_grid = [["🟫" for _ in range(columns)] for _ in range(rows)]
        valid_patterns = [[9], [9, 8], [9, 8, 7], [9, 8, 7, 6]]
        global last_apple_patterns
        available_patterns = valid_patterns.copy()
        if last_apple_patterns and last_apple_patterns[-1] in available_patterns:
            available_patterns.remove(last_apple_patterns[-1])
        if not available_patterns:
            available_patterns = valid_patterns.copy()
        selected_pattern = random.choice(available_patterns)
        last_apple_patterns.append(selected_pattern)
        if len(last_apple_patterns) > 3:
            last_apple_patterns.pop(0)
        for row_index in selected_pattern:
            col = random.randint(0, columns - 1)
            base_grid[row_index][col] = "🍎"
        grid_text = "\n".join("".join(row) for row in base_grid)
        game_text = f"✅ إشارة جديدة لمدة ٥ دقائق ⏰\n🍏 Apple of Fortune 🍏\n\n{grid_text}"
        await send_text_safe(user_client, user_target_channel, game_text)
        log.info(f"✅ [{datetime.now(TIMEZONE)}] نموذج لعبة التفاحة تم إرساله")
        await asyncio.sleep(300)
        await send_congratulations_message()
    except Exception as e:
        log.error(f"❌ [{datetime.now(TIMEZONE)}] خطأ في إرسال لعبة التفاحة: {e}")

async def send_congratulations_message():
    try:
        await send_text_safe(user_client, user_target_channel, GAME_CONGRATS_TEXT)
        log.info(f"✅ [{datetime.now(TIMEZONE)}] رسالة التهنئة تم إرسالها")
        await asyncio.sleep(300)
        await start_apple_game_sequence()
    except Exception as e:
        log.error(f"❌ [{datetime.now(TIMEZONE)}] خطأ في إرسال رسالة التهنئة: {e}")

async def start_apple_game_sequence():
    try:
        await send_text_safe(user_client, user_target_channel, GAME_INTRO_TEXT)
        log.info(f"⏱️ [{datetime.now(TIMEZONE)}] رسالة 'انتظر إشارة جديدة' تم إرسالها")
        await asyncio.sleep(300)
        await send_apple_game()
    except Exception as e:
        log.error(f"❌ [{datetime.now(TIMEZONE)}] خطأ في بدء دورة لعبة التفاحة: {e}")

async def send_plan_one():
    try:
        await send_photos_with_caption(user_client, user_target_channel, PLAN_ONE_IMAGES, PLAN_ONE_TEXT)
        log.info(f"📢 [{datetime.now(TIMEZONE)}] Plan One تم الإرسال")
    except Exception as e:
        log.error(f"❌ [{datetime.now(TIMEZONE)}] خطأ في إرسال Plan One: {e}")

async def send_plan_two():
    try:
        await send_photos_with_caption(user_client, user_target_channel, PLAN_TWO_IMAGES, PLAN_TWO_TEXT)
        log.info(f"📢 [{datetime.now(TIMEZONE)}] Plan Two تم الإرسال")
    except Exception as e:
        log.error(f"❌ [{datetime.now(TIMEZONE)}] خطأ في إرسال Plan Two: {e}")

async def send_plan_three():
    try:
        await send_photo_with_caption(user_client, user_target_channel, PLAN_THREE_IMAGE, PLAN_THREE_TEXT)
        log.info(f"📢 [{datetime.now(TIMEZONE)}] Plan Three تم الإرسال")
    except Exception as e:
        log.error(f"❌ [{datetime.now(TIMEZONE)}] خطأ في إرسال Plan Three: {e}")

# ---------------- Welcome Bot Logic ----------------
async def send_followup_messages(user_id: int):
    lock = get_user_lock(user_id)
    if lock.locked():
        log.info(f"User {user_id} already being processed — skipping duplicate.")
        return False
    async with lock:
        sender = get_sender_client()
        try:
            await safe_sleep(DELAY_BETWEEN_MESSAGES)
            await send_text_safe(sender, user_id, SECOND_MSG, parse_mode="md")
            await safe_sleep(DELAY_BETWEEN_MESSAGES)
            await send_photos_with_caption(sender, user_id, APPLE_GAME_PHOTOS, THIRD_MSG)
            await safe_sleep(DELAY_BETWEEN_MESSAGES)
            await send_text_safe(sender, user_id, FOURTH_MSG, parse_mode="md")
            users_sent.add(user_id)
            save_state()
            log.info(f"✅ Completed followups for {user_id}")
        except Exception as e:
            log.error(f"❌ Error sending followup messages to {user_id}: {e}")

async def send_welcome_to_user(user_entity, user_name: str = "عضو جديد"):
    sender = get_sender_client()
    user_id = user_entity.id if hasattr(user_entity, "id") else user_entity
    lock = get_user_lock(user_id)
    if lock.locked():
        log.info(f"User {user_id} already being processed — skipping welcome.")
        return False
    async with lock:
        try:
            await send_text_safe(sender, user_id, WELCOME_MSG, parse_mode="md")
            users_welcomed.add(user_id)
            save_state()
            log.info(f"✅ Sent initial welcome to {user_id}")
        except Exception as e:
            log.error(f"❌ Failed to send initial welcome to {user_id}: {e}")

# ---------------- Daily Scheduler ----------------
async def daily_scheduler():
    sent_today = {"plan1": False, "plan2": False, "plan3": False}
    log.info("📅 Daily scheduler started.")
    while True:
        now = datetime.now(TIMEZONE)
        
        # Reset at midnight (00:00)
        if now.hour == 0 and now.minute == 0 and now.second < 10:
            sent_today = {"plan1": False, "plan2": False, "plan3": False}
            log.info("🔄 Reset daily sent flags")

        # Send plans at specific times
        if now.hour == 20 and now.minute == 0 and not sent_today["plan1"]:
            await send_plan_one()
            sent_today["plan1"] = True
        if now.hour == 22 and now.minute == 0 and not sent_today["plan2"]:
            await send_plan_two()
            sent_today["plan2"] = True
        if now.hour == 0 and now.minute == 0 and not sent_today["plan3"]:
            await send_plan_three()
            sent_today["plan3"] = True
        
        await asyncio.sleep(60)

# ---------------- Bot Status Check ----------------
async def check_bot_status():
    if bot_client and bot_started:
        try:
            me = await bot_client.get_me()
            log.info(f"✅ البوت يعمل كـ: @{me.username} (ID: {me.id})")
            return True
        except Exception as e:
            log.error(f"❌ البوت غير متصل: {e}")
            return False
    else:
        log.warning("⚠️ البوت غير مفعل (BOT_TOKEN غير مستخدم)")
        return False

# ---------------- Bot Handlers Setup ----------------
def setup_bot_handlers():
    """إعداد handlers البوت بعد التأكد من اتصاله"""
    if bot_client and bot_started:
        
        @bot_client.on(events.NewMessage(pattern="/start"))
        async def start_handler(event):
            log.info(f"🎯 START HANDLER TRIGGERED - User: {event.sender_id}")
            try:
                user_id = event.sender_id
                if user_id not in users_welcomed:
                    await send_text_safe(bot_client, user_id, WELCOME_MSG, parse_mode="md")
                    users_welcomed.add(user_id)
                    save_state()
                    log.info(f"✅ Sent /start welcome to {user_id}")
                    
                    # إرسال رسائل المتابعة بعد 5 ثواني
                    await asyncio.sleep(5)
                    asyncio.create_task(send_followup_messages(user_id))
                    
                else:
                    log.info(f"⚠️ /start from {user_id} ignored (already welcomed)")
            except Exception as e:
                log.error(f"❌ Error in start_handler: {e}")

        @bot_client.on(events.NewMessage(incoming=True, func=lambda e: e.is_private))
        async def pm_handler(event):
            if event.raw_text and event.raw_text.strip() != "/start":
                log.info(f"💬 PM HANDLER TRIGGERED - User: {event.sender_id}, Text: {event.raw_text}")
                try:
                    user_id = event.sender_id
                    asyncio.create_task(send_followup_messages(user_id))
                except Exception as e:
                    log.error(f"❌ Error in pm_handler: {e}")

        log.info("✅ Bot handlers registered successfully")

# ---------------- Events Handlers ----------------
@user_client.on(events.Raw(types=[UpdatePendingJoinRequests]))
async def handle_join_requests(event):
    try:
        log.info("👥 Detected pending join requests event.")
        if not user_target_channel:
            log.warning("No target channel set - skipping auto-approve.")
            return
        try:
            await user_client(HideAllChatJoinRequestsRequest(peer=user_target_channel, approved=True, link=None))
            log.info("✅ Approved pending join requests.")
        except FloodWaitError as fe:
            log.warning(f"FloodWait during approve: wait {fe.seconds}s")
            await safe_sleep(fe.seconds + 1)
        except Exception as e:
            log.error(f"❌ Error approving requests: {e}")
        if hasattr(event, "recent_requesters") and event.recent_requesters:
            log.info(f"👤 Recent requesters: {len(event.recent_requesters)}")
            for uid in event.recent_requesters:
                try:
                    ent = await safe_get_entity(user_client, uid)
                    if not ent:
                        log.warning(f"Skipping welcome for UID {uid} - entity not found")
                        continue
                    name = getattr(ent, "first_name", "عضو جديد")
                    await send_welcome_to_user(ent, name)
                    await safe_sleep(1.5)
                except Exception as e:
                    log.error(f"❌ Error welcoming uid {uid}: {e}")
    except Exception as e:
        log.error(f"❌ Error in handle_join_requests: {e}")

@user_client.on(events.ChatAction())
async def handle_chat_action(event):
    try:
        if not user_target_channel:
            return
        chat_id = getattr(event.chat, "id", getattr(event, "chat_id", None))
        target_id = getattr(user_target_channel, "id", getattr(user_target_channel, "channel_id", None))
        if chat_id == target_id:
            if getattr(event, "user_joined", False) or getattr(event, "user_added", False):
                user = await safe_get_entity(user_client, event.user_id)
                if not user:
                    log.warning(f"Skipping welcome for user ID {event.user_id} - entity not found")
                    return
                name = getattr(user, "first_name", "عضو جديد")
                log.info(f"👤 User joined via ChatAction: {user.id} / {name}")
                await send_welcome_to_user(user, name)
    except Exception as e:
        log.error(f"❌ Error in handle_chat_action: {e}")

# ---------------- helper: find target channel once ----------------
async def find_target_channel_once() -> Optional[object]:
    try:
        return await user_client.get_entity(CHANNEL_IDENTIFIER)
    except Exception as e:
        log.error(f"❌ Error finding target channel: {e}")
        return None

# ---------------- main ----------------
async def main():
    global message_host, user_target_channel, bot_started
    load_state()

    # start user client
    try:
        await user_client.start(PHONE)
        me = await user_client.get_me()
        log.info(f"✅ User client started as @{getattr(me,'username','unknown')}")
    except Exception as e:
        log.critical(f"❌ Failed to start user client: {e}")
        return

    # start bot client if provided
    if bot_client and BOT_TOKEN:
        try:
            await bot_client.start(bot_token=BOT_TOKEN)
            binfo = await bot_client.get_me()
            bot_started = True
            log.info(f"✅ Bot client started as @{getattr(binfo,'username','unknown')}")
            
            # التحقق من حالة البوت وتسجيل الـ handlers
            bot_status = await check_bot_status()
            if bot_status:
                setup_bot_handlers()
            else:
                log.warning("⚠️ Bot handlers not registered due to connection issues")
                
        except Exception as e:
            log.error(f"❌ Failed to start bot client: {e}")
            bot_started = False

    # find target channel
    log.info("🔍 Searching for target channel...")
    user_target_channel = await find_target_channel_once()
    if not user_target_channel:
        log.critical(f"❌ Could not find target channel '{CHANNEL_IDENTIFIER}'. Please set TELEGRAM_CHANNEL correctly and ensure the account has access.")
        try:
            if user_client.is_connected(): 
                await user_client.disconnect()
            if bot_client and bot_started and bot_client.is_connected(): 
                await bot_client.disconnect()
        except Exception:
            pass
        return

    log.info(f"🎯 Target channel set: {getattr(user_target_channel,'title', str(user_target_channel))}")

    # اختيار host الرسائل
    message_host = bot_client if (bot_client and bot_started) else user_client
    
    if message_host == user_client:
        log.info("📞 Listening for PMs on the user account.")
    else:
        log.info("🤖 Listening for PMs on the bot account.")

    # اختبار إرسال رسالة ترحيب تلقائية للتحقق
    try:
        test_msg = "✅ البوت يعمل الآن! جاهز لاستقبال الأعضاء الجدد."
        await send_text_safe(user_client, user_target_channel, test_msg)
        log.info("🧪 Test message sent to channel")
    except Exception as e:
        log.error(f"❌ Test message failed: {e}")

    log.info("🚀 Ready — listening for events.")

    # تشغيل جميع المهام
    try:
        await asyncio.gather(
            daily_scheduler(),
            start_apple_game_sequence(),
            user_client.run_until_disconnected(),
            bot_client.run_until_disconnected() if bot_client and bot_started else asyncio.sleep(999999)
        )
    except Exception as e:
        log.error(f"❌ Error in main loop: {e}")
    finally:
        try:
            if user_client.is_connected(): 
                await user_client.disconnect()
            if bot_client and getattr(bot_client, "is_connected", lambda: False)(): 
                await bot_client.disconnect()
        except Exception:
            pass
        log.info("🛑 Shutdown complete.")

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log.info("⏹️ Interrupted by user.")
    except Exception as e:
        log.error(f"💥 Error in main run: {e}")