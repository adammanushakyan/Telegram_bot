
import asyncio
import html
import os
import tempfile
import requests
import edge_tts

from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, CallbackQuery, FSInputFile
from aiogram.filters import CommandStart
from aiogram.utils.keyboard import InlineKeyboardBuilder


# ==========================================
# BOT CONFIGURATION
# ==========================================

BOT_TOKEN = "9022619021:AAFoaew2QOyryvVSsLsymDyoJTUrsZmODpU"

if not BOT_TOKEN or BOT_TOKEN == "PASTE_YOUR_BOT_TOKEN_HERE":
    raise ValueError("Please enter your Telegram bot token!")


bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

WALLPAPER = "welcome.jpg"

users = {}
translation_lock = asyncio.Semaphore(5)


# ==========================================
# LANGUAGES
# ==========================================

LANGUAGES = {
    "en_hy": ("en", "hy", "🇬🇧 English → 🇦🇲 Armenian"),
    "en_ru": ("en", "ru", "🇬🇧 English → 🇷🇺 Russian"),

    "ru_hy": ("ru", "hy", "🇷🇺 Russian → 🇦🇲 Armenian"),
    "ru_en": ("ru", "en", "🇷🇺 Russian → 🇬🇧 English"),

    "hy_ru": ("hy", "ru", "🇦🇲 Armenian → 🇷🇺 Russian"),
    "hy_en": ("hy", "en", "🇦🇲 Armenian → 🇬🇧 English"),

    "uk_ru": ("uk", "ru", "🇺🇦 Ukrainian → 🇷🇺 Russian"),
    "uk_hy": ("uk", "hy", "🇺🇦 Ukrainian → 🇦🇲 Armenian"),
    "uk_en": ("uk", "en", "🇺🇦 Ukrainian → 🇬🇧 English"),

    "ru_uk": ("ru", "uk", "🇷🇺 Russian → 🇺🇦 Ukrainian"),
    "hy_uk": ("hy", "uk", "🇦🇲 Armenian → 🇺🇦 Ukrainian"),
    "en_uk": ("en", "uk", "🇬🇧 English → 🇺🇦 Ukrainian"),
}


# ==========================================
# FEMALE NEURAL VOICES
# ==========================================

VOICES = {
    "en": "en-US-AriaNeural",
    "hy": "hy-AM-AnahitNeural",
    "ru": "ru-RU-SvetlanaNeural",
    "uk": "uk-UA-PolinaNeural",
}


# ==========================================
# TRANSLATION SYSTEM
# ==========================================

def translate_sync(text, source, target):

    response = requests.get(
        "https://api.mymemory.translated.net/get",
        params={
            "q": text,
            "langpair": f"{source}|{target}"
        },
        timeout=30
    )

    response.raise_for_status()

    data = response.json()

    if int(data.get("responseStatus", 0)) != 200:
        raise RuntimeError(
            data.get(
                "responseDetails",
                "Translation service failed."
            )
        )

    result = data.get("responseData", {}).get(
        "translatedText"
    )

    if not result:
        raise RuntimeError("Empty translation.")

    return result


async def translate_text(text, source, target):

    async with translation_lock:

        return await asyncio.to_thread(
            translate_sync,
            text,
            source,
            target
        )


# ==========================================
# TEXT TO SPEECH
# ==========================================

async def create_voice(text, language):

    voice = VOICES.get(language)

    if not voice:
        raise RuntimeError(
            f"No voice configured for {language}"
        )

    path = None

    try:

        temp_file = tempfile.NamedTemporaryFile(
            suffix=".mp3",
            delete=False
        )

        path = temp_file.name
        temp_file.close()

        # Special settings for Armenian pronunciation.
        if language == "hy":
            rate = "-8%"
            pitch = "+0Hz"
        else:
            rate = "-5%"
            pitch = "+0Hz"

        communicator = edge_tts.Communicate(
            text=text,
            voice=voice,
            rate=rate,
            pitch=pitch,
            volume="+0%"
        )

        await communicator.save(path)

        if not os.path.exists(path):
            raise RuntimeError("Audio file was not created.")

        if os.path.getsize(path) < 100:
            raise RuntimeError("Audio file is empty.")

        return path

    except Exception:

        if path and os.path.exists(path):
            os.remove(path)

        raise


# ==========================================
# SEND VOICE MESSAGE
# ==========================================

async def send_voice(message, text, language):

    path = None

    for attempt in range(3):

        try:

            path = await create_voice(
                text,
                language
            )

            voice_file = FSInputFile(
                path,
                filename="voice.mp3"
            )

            # Voice message without caption,
            # title or performer.
            await message.answer_voice(
                voice=voice_file
            )

            print(
                f"VOICE SUCCESS: {language}"
            )

            return

        except Exception as error:

            print(
                f"TTS ERROR ({attempt + 1}/3):",
                repr(error)
            )

            if attempt < 2:
                await asyncio.sleep(2)

        finally:

            if path and os.path.exists(path):
                os.remove(path)

            path = None

    await message.answer(
        "⚠️ Voice generation is temporarily unavailable.\n"
        "Your translation is still available above."
    )


# ==========================================
# MAIN MENU
# ==========================================

def menu():

    kb = InlineKeyboardBuilder()

    buttons = [
        ("🇬🇧 EN → 🇦🇲 HY", "en_hy"),
        ("🇬🇧 EN → 🇷🇺 RU", "en_ru"),

        ("🇷🇺 RU → 🇦🇲 HY", "ru_hy"),
        ("🇷🇺 RU → 🇬🇧 EN", "ru_en"),

        ("🇦🇲 HY → 🇷🇺 RU", "hy_ru"),
        ("🇦🇲 HY → 🇬🇧 EN", "hy_en"),

        ("🇺🇦 UK → 🇷🇺 RU", "uk_ru"),
        ("🇺🇦 UK → 🇦🇲 HY", "uk_hy"),

        ("🇺🇦 UK → 🇬🇧 EN", "uk_en"),
        ("🇷🇺 RU → 🇺🇦 UK", "ru_uk"),

        ("🇦🇲 HY → 🇺🇦 UK", "hy_uk"),
        ("🇬🇧 EN → 🇺🇦 UK", "en_uk"),
    ]

    for button_text, key in buttons:

        kb.button(
            text=button_text,
            callback_data=f"lang:{key}"
        )

    kb.adjust(2)

    return kb.as_markup()


# ==========================================
# BACK BUTTON
# ==========================================

def back():

    kb = InlineKeyboardBuilder()

    kb.button(
        text="🏠 MAIN MENU",
        callback_data="back"
    )

    kb.adjust(1)

    return kb.as_markup()


# ==========================================
# WELCOME MESSAGE
# ==========================================

def welcome_text():

    return (
        "━━━━━━━━━━━━━━━━━━━━\n"
        "🌌 <b>POLYGLOT TRANSLATOR PRO</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"

        "✨ Welcome to your premium translator!\n\n"

        "🌍 <b>SUPPORTED LANGUAGES</b>\n\n"

        "🇬🇧 English\n"
        "🇦🇲 Armenian\n"
        "🇷🇺 Russian\n"
        "🇺🇦 Ukrainian\n\n"

        "━━━━━━━━━━━━━━━━━━━━\n"

        "⚡ <b>FAST TRANSLATION</b>\n"
        "🔊 <b>FEMALE NEURAL VOICES</b>\n"
        "💎 <b>12 TRANSLATION DIRECTIONS</b>\n\n"

        "━━━━━━━━━━━━━━━━━━━━\n"

        "💜 Translate • Listen • Explore\n\n"

        "👇 <b>SELECT YOUR LANGUAGE PAIR</b>"
    )


# ==========================================
# START COMMAND
# ==========================================

@dp.message(CommandStart())
async def start(message: Message):

    users.pop(message.from_user.id, None)

    if os.path.exists(WALLPAPER):

        await message.answer_photo(
            photo=FSInputFile(WALLPAPER),
            caption="🌌 <b>WELCOME TO POLYGLOT PRO</b>",
            parse_mode="HTML"
        )

    await message.answer(
        welcome_text(),
        reply_markup=menu(),
        parse_mode="HTML"
    )


# ==========================================
# LANGUAGE SELECTION
# ==========================================

@dp.callback_query(F.data.startswith("lang:"))
async def choose(callback: CallbackQuery):

    key = callback.data.split(":")[1]

    if key not in LANGUAGES:

        await callback.answer("Invalid selection!")
        return

    users[callback.from_user.id] = key

    name = LANGUAGES[key][2]

    await callback.message.edit_text(

        "━━━━━━━━━━━━━━━━━━━━\n"
        "💎 <b>LANGUAGE SELECTED</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"

        f"🌐 <b>{html.escape(name)}</b>\n\n"

        "━━━━━━━━━━━━━━━━━━━━\n"

        "📝 Send your text below.\n\n"

        "🔊 Neural voice pronunciation included!\n\n"

        "━━━━━━━━━━━━━━━━━━━━\n"

        "💜 Ready to translate!",

        reply_markup=back(),
        parse_mode="HTML"
    )

    await callback.answer("✨ Language selected!")


# ==========================================
# BACK TO MAIN MENU
# ==========================================

@dp.callback_query(F.data == "back")
async def go_back(callback: CallbackQuery):

    users.pop(callback.from_user.id, None)

    await callback.message.edit_text(
        welcome_text(),
        reply_markup=menu(),
        parse_mode="HTML"
    )

    await callback.answer()


# ==========================================
# TRANSLATION HANDLER
# ==========================================

@dp.message(F.text)
async def translate(message: Message):

    key = users.get(message.from_user.id)

    if not key:

        await message.answer(
            "🌍 Please select a language direction first!",
            reply_markup=menu()
        )

        return

    if len(message.text) > 3000:

        await message.answer(
            "⚠️ Maximum text length is 3000 characters."
        )

        return

    source, target, name = LANGUAGES[key]

    wait = await message.answer(
        "⏳ <b>TRANSLATING...</b>\n\n"
        "💜 Please wait a moment.",
        parse_mode="HTML"
    )

    try:

        result = await translate_text(
            message.text,
            source,
            target
        )

        await wait.edit_text(

            "━━━━━━━━━━━━━━━━━━━━\n"
            "💎 <b>TRANSLATION COMPLETE</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"

            "🌐 <b>LANGUAGE PAIR</b>\n"
            f"{html.escape(name)}\n\n"

            "━━━━━━━━━━━━━━━━━━━━\n"

            "📝 <b>ORIGINAL TEXT</b>\n"
            f"<code>{html.escape(message.text)}</code>\n\n"

            "━━━━━━━━━━━━━━━━━━━━\n"

            "✨ <b>TRANSLATED TEXT</b>\n"
            f"<blockquote>{html.escape(result)}</blockquote>\n\n"

            "━━━━━━━━━━━━━━━━━━━━\n"
            "🔊 Generating voice...",

            reply_markup=back(),
            parse_mode="HTML"
        )

        # Voice errors are handled separately.
        await send_voice(
            message,
            result,
            target
        )

    except Exception as error:

        print(
            "TRANSLATION ERROR:",
            repr(error)
        )

        await wait.edit_text(

            "⚠️ <b>TRANSLATION ERROR</b>\n\n"

            "The translation service is temporarily unavailable.\n\n"

            "Please try again later.",

            parse_mode="HTML"
        )


# ==========================================
# OTHER MESSAGES
# ==========================================

@dp.message()
async def other(message: Message):

    await message.answer(
        "⚠️ Please send text to translate."
    )


# ==========================================
# START BOT
# ==========================================

async def main():

    print("━━━━━━━━━━━━━━━━━━━━━━━━")
    print("🌌 POLYGLOT TRANSLATOR PRO")
    print("💎 PREMIUM BOT STARTED!")
    print("🇦🇲 ARMENIAN: AnahitNeural")
    print("🔊 FEMALE NEURAL VOICES")
    print("━━━━━━━━━━━━━━━━━━━━━━━━")

    try:

        await dp.start_polling(bot)

    finally:

        await bot.session.close()


# ==========================================
# RUN
# ==========================================

if __name__ == "__main__":

    asyncio.run(main())
