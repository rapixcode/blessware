
import asyncio
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pyautogui
from telebot.async_telebot import AsyncTeleBot
from telebot.storage import StateMemoryStorage

# ── Working directory ─────────────────────────────────────────────────────
os.chdir(Path(__file__).parent.resolve())

# Suppress Qt noisy log output BEFORE any GUI imports
os.environ["QT_LOGGING_RULES"] = "*.debug=false;*.warning=false"

import config as cfg
from automation import (
    check_and_download_images,
    check_version,
    download_file,
    find_text_on_screen,
    init_coords,
    rec_to_serv,
    replace_and_restart,
    restart_script,
    setup_tesseract,
    update_rage_mp_config,
)
from bot import setup_bot
from db import (
    check_key,
    clean_old_stats,
    get_hwid,
    remove_active_user,
)
from logger_setup import logger
from state import state


async def run_reconnect_check() -> None:
    """
    Background task: once per day at target_time, trigger a server reconnect.
    Uses >= comparison to avoid missing the exact time tick.
    """
    target_time = "07:03"
    moscow_tz = ZoneInfo("Europe/Moscow")

    while True:
        try:
            current_time = datetime.now(moscow_tz).strftime("%H:%M")
            if current_time >= target_time:
                logger.info("Запуск переподключения по расписанию…")
                allowed_chat_id = cfg.get_config().get("allowed_chat_id")
                if allowed_chat_id:
                    await rec_to_serv({"chat": {"id": allowed_chat_id}})
                    logger.info("Переподключение выполнено")
                else:
                    logger.error("allowed_chat_id не установлен, пропуск переподключения")

                # Sleep until 23:59 so we don't re-trigger today
                await asyncio.sleep(24 * 3600 - 180)
                # Reset hour fraction so we don't skip tomorrow
                continue

            await asyncio.sleep(30)
        except Exception as e:
            logger.error(f"Ошибка в цикле проверки времени: {e}")
            await asyncio.sleep(30)


async def kickrec() -> None:
    """Background task: if the character is kicked (screen says "closed"), reconnect."""
    while True:
        try:
            closed = await find_text_on_screen("closed")
            if closed:
                logger.info("Персонаж был кикнут с сервера, перезахожу…")
                allowed_chat_id = cfg.get_config().get("allowed_chat_id")
                if allowed_chat_id:
                    await rec_to_serv({"chat": {"id": allowed_chat_id}})
                else:
                    logger.error("allowed_chat_id не установлен, пропуск авто-реконекта")
                    break
            await asyncio.sleep(10)
        except Exception as e:
            logger.error(f"Ошибка при проверке кика: {e}")
            await asyncio.sleep(10)


async def main() -> None:
    """Application startup sequence."""
    logger.debug("Запуск программы")

    # ── Reset auth on fresh start (not --restarted) ────────────────────────
    if "--restarted" not in sys.argv:
        CONFIG = cfg.get_config()
        CONFIG["is_authorized"] = False
        cfg.save_config(CONFIG)
        logger.info("Сброс is_authorized при обычном запуске")

    # ── Tesseract ──────────────────────────────────────────────────────────
    if not setup_tesseract():
        print("Программа не может продолжить работу без Tesseract. "
              "Установите его и перезапустите.")
        await asyncio.sleep(5)
        raise SystemExit(1)

    # ── RAGE MP ────────────────────────────────────────────────────────────
    update_rage_mp_config()

    # ── Images ─────────────────────────────────────────────────────────────
    if not check_and_download_images():
        print("Ошибка: не все изображения доступны. Проверьте логи и URL-адреса.")
        await asyncio.sleep(3)
        raise SystemExit(1)

    # ── Version check + update ─────────────────────────────────────────────
    print("Проверка версии…")
    remote_version, status = check_version()
    CONFIG = cfg.get_config()

    if remote_version and remote_version != CONFIG["version"]:
        print(f"Новая версия доступна: {remote_version}! Начинаю обновление…")
        temp_file = Path(cfg.PROJECT_DIR / "update_temp_file.exe")
        try:
            if download_file(cfg.UPDATE_URL, temp_file):
                print("Файл обновления успешно скачан. Устанавливаем обновление…")
                replace_and_restart(temp_file, new_version=remote_version)
                # replace_and_restart calls sys.exit — we never reach here
            else:
                print("Не удалось скачать обновление. Продолжаем с текущей версией…")
                logger.error("Failed to download update, continuing with current version")
        except Exception as e:
            print(f"Ошибка обновления: {e}. Продолжаем с текущей версией…")
            logger.error(f"Update failed: {e}, continuing with current version")
    else:
        print(f"Версия: {CONFIG['version']}")
        if status == "updating":
            print("Внимание: скрипт обновляется, возможны проблемы")

    # ── Admin notification bot ─────────────────────────────────────────────
    state.bot2 = AsyncTeleBot(cfg.BOT2_TOKEN)
    logger.debug("Admin bot (bot2) initialised")

    # ── Authorisation ──────────────────────────────────────────────────────
    if not CONFIG.get("is_authorized", False):
        print("Введите ключ активации для доступа к blessware: ", end="")
        key = input().strip()
        result = await check_key(key)
        if not result["status"]:
            print(f"Ошибка: {result['message']}")
            await asyncio.sleep(3)
            raise SystemExit(1)
        print("Доступ разрешен. Добро пожаловать в blessware!")
        logger.debug("Ключ проверен, доступ разрешен")
    else:
        print("Авторизация подтверждена. Добро пожаловать в blessware!")
        logger.debug("Пропущена проверка ключа, используется сохранённая авторизация")

    # ── Main bot ──────────────────────────────────────────────────────────
    try:
        bot_token = cfg.get_config_value("token", "Введите токен бота: ")
        state.bot = AsyncTeleBot(bot_token, state_storage=StateMemoryStorage())
        logger.debug("Бот инициализирован")
    except Exception as e:
        logger.error(f"Ошибка инициализации бота: {e}")
        print(f"Ошибка токена: {e}")
        raise SystemExit(1)

    # ── User config values ─────────────────────────────────────────────────
    state.password = cfg.get_config_value("password", "Введите пароль GTA 5 RP: ")
    state.server = cfg.get_config_value("server", "Введите сервер: ")

    # ── Wire up handlers ───────────────────────────────────────────────────
    setup_bot()
    logger.debug("Обработчики бота настроены")

    # ── Load coordinates ───────────────────────────────────────────────────
    init_coords()

    # ── Background tasks ───────────────────────────────────────────────────
    asyncio.create_task(run_reconnect_check(), name="reconnect-check")
    logger.debug("Запущена фоновая задача проверки переподключения")

    asyncio.create_task(kickrec(), name="kick-rec")
    logger.debug("Запущен авто-реконект при кике")

    asyncio.create_task(clean_old_stats(), name="clean-old-stats")

    # ── Start polling ──────────────────────────────────────────────────────
    try:
        logger.debug("Запуск polling")
        await state.bot.polling(none_stop=True, timeout=60)
    except Exception as e:
        logger.error(f"Ошибка в polling: {e}")
        print(f"Ошибка polling: {e}")
        raise
    finally:
        # Clean up active user unless we are restarting (is_authorized stays True)
        if state.current_user_id and not cfg.get_config().get("is_authorized", False):
            remove_active_user(state.current_user_id)


if __name__ == "__main__":
    pyautogui.FAILSAFE = True
    pyautogui.PAUSE = 0.5

    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nПрограмма завершена пользователем")
        logger.info("Завершено пользователем")
        if state.current_user_id and not cfg.get_config().get("is_authorized", False):
            remove_active_user(state.current_user_id)
    except SystemExit:
        pass  # deliberate exit by our code
    except Exception as e:
        print(f"Критическая ошибка: {e}")
        logger.error(f"Критическая ошибка: {e}")
        if state.current_user_id and not cfg.get_config().get("is_authorized", False):
            remove_active_user(state.current_user_id)
