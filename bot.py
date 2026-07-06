"""
Telegram bot handlers for Blessware.
All message, command, and callback handlers are registered in setup_bot().
"""
import asyncio
import os
import subprocess
from typing import Dict

from telebot import types
from telebot.handler_backends import State, StatesGroup

import config as cfg
from automation import (
    antiafk,
    enter_server,
    lottery,
    open_game,
    rec_to_serv,
    restart_script,
    roulette,
    take_screenshot,
)
from db import (
    generate_stats_image,
    get_active_users_count,
    get_hwid,
    get_stats,
    update_active_user,
)
from logger_setup import logger
from state import state


class CoordStates(StatesGroup):
    """Finite states for the coordinate-recording flow."""
    roulette_casino = State()
    roulette_app = State()
    roulette_button = State()
    lottery_app = State()
    lottery_button = State()


def setup_bot() -> None:
    """Register all message / callback handlers on the shared bot instance."""
    if state.bot is None:
        raise RuntimeError("state.bot is None — call setup_bot() after initializing the bot")

    # ── Stats callback ─────────────────────────────────────────────────────
    @state.bot.callback_query_handler(func=lambda call: call.data.startswith("stats_"))
    async def process_callback(call):
        await send_stats(call)

    # ── /start ─────────────────────────────────────────────────────────────
    @state.bot.message_handler(commands=["start"])
    async def send_welcome(message):
        current_chat_id = message.chat.id
        logger.debug(f"Получена команда /start от {message.from_user.id}, chat_id={current_chat_id}")

        CONFIG = cfg.get_config()
        # Register first user's chat_id
        if CONFIG.get("allowed_chat_id") is None:
            CONFIG["allowed_chat_id"] = current_chat_id
            cfg.save_config(CONFIG)
            logger.info(f"Сохранен chat_id первого пользователя: {current_chat_id}")
        elif current_chat_id != CONFIG["allowed_chat_id"]:
            logger.warning(
                f"Доступ запрещен: chat_id {current_chat_id} != "
                f"{CONFIG['allowed_chat_id']}"
            )
            await state.bot.send_message(
                current_chat_id,
                "Ошибка: доступ разрешен только для авторизованного пользователя.",
            )
            return

        hwid = get_hwid() or "unknown"
        state.current_user_id = current_chat_id
        update_active_user(current_chat_id, hwid)
        active_count = get_active_users_count()

        markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
        buttons = [
            "Настройки анти-афк",
            "Прокрутить рулетку",
            "Настройки авто-рулетки",
            "Купить лотерейный билет",
            "Настройки авто-лотереи",
            "Сделать скриншот экрана",
            "Запустить игру",
            "Перезапустить игру",
            "Переподключиться к серверу",
            "Перезагрузить скрипт",
            "Выключить ПК",
            "Перезагрузить ПК",
            "Показать статистику",
            "[ВАЖНО] Запись координат",
        ]
        for i in range(0, len(buttons), 2):
            markup.add(*[types.KeyboardButton(b) for b in buttons[i : i + 2]])

        await state.bot.reply_to(
            message,
            f"Привет, {message.from_user.first_name}! Это бот Blessware\n"
            f"Версия: {CONFIG['version']}\n"
            f"Поддержка: @blesswaresup\n"
            f"Активных пользователей: {active_count}",
            reply_markup=markup,
        )
        logger.debug("Отправлено приветственное сообщение")

    # ── /restart ────────────────────────────────────────────────────────────
    @state.bot.message_handler(commands=["restart"])
    async def handle_restart(message):
        current_chat_id = message.chat.id
        CONFIG = cfg.get_config()
        if current_chat_id != CONFIG.get("allowed_chat_id"):
            logger.warning(f"Команда /restart отклонена: chat_id {current_chat_id}")
            await state.bot.send_message(
                current_chat_id,
                "Ошибка: доступ разрешен только для авторизованного пользователя.",
            )
            return
        await state.bot.send_message(current_chat_id, "Перезагружаю скрипт...")
        logger.info("Команда /restart получена, инициирую перезагрузку")
        restart_script()

    # ── Text messages (button presses) ──────────────────────────────────────
    @state.bot.message_handler(content_types=["text"])
    async def handle_text(message) -> None:
        current_chat_id = message.chat.id
        text = message.text
        logger.debug(f"Получено сообщение: {text} от {message.from_user.id}, chat_id={current_chat_id}")

        CONFIG = cfg.get_config()
        allowed_chat_id = CONFIG.get("allowed_chat_id")

        # Access control
        if current_chat_id != allowed_chat_id:
            logger.warning(f"Сообщение отклонено: chat_id {current_chat_id}")
            await state.bot.send_message(
                current_chat_id,
                "Ошибка: доступ разрешен только для авторизованного пользователя.",
            )
            return

        # Heartbeat
        if state.current_user_id:
            update_active_user(state.current_user_id, get_hwid() or "unknown")

        markup = types.ReplyKeyboardMarkup(resize_keyboard=True)

        try:
            # ── Coord recording menu ────────────────────────────────────
            if text == "[ВАЖНО] Запись координат":
                markup.add(
                    types.KeyboardButton("Координаты рулетки"),
                    types.KeyboardButton("Координаты лотереи"),
                    types.KeyboardButton("Сохранить координаты"),
                    types.KeyboardButton("Назад в главное меню"),
                )
                await state.bot.send_message(
                    allowed_chat_id, "Меню записи координат", reply_markup=markup
                )

            elif text == "Координаты рулетки":
                markup.add(
                    types.KeyboardButton("Казик"),
                    types.KeyboardButton("Рулетка в приложении"),
                    types.KeyboardButton("Кнопка прокрута"),
                    types.KeyboardButton("Назад в главное меню"),
                )
                await state.bot.send_message(
                    allowed_chat_id, "Меню координат рулетки", reply_markup=markup
                )

            elif text == "Координаты лотереи":
                markup.add(
                    types.KeyboardButton("Приложение"),
                    types.KeyboardButton("Кнопка покупки"),
                    types.KeyboardButton("Назад в главное меню"),
                )
                await state.bot.send_message(
                    allowed_chat_id, "Меню координат лотереи", reply_markup=markup
                )

            # ── Record individual coordinate ────────────────────────────
            elif text in ("Казик", "Рулетка в приложении", "Кнопка прокрута",
                          "Приложение", "Кнопка покупки"):
                await _handle_record_coord(text, allowed_chat_id, message)

            # ── Save coords ─────────────────────────────────────────────
            elif text == "Сохранить координаты":
                from automation import save_coords
                await state.bot.send_message(allowed_chat_id, "Сохраняю координаты...")
                save_coords()
                await state.bot.send_message(allowed_chat_id, "Координаты сохранены!")

            # ── Settings sub-menus ──────────────────────────────────────
            elif text == "Настройки анти-афк":
                markup.add(
                    types.KeyboardButton("Включить анти-афк"),
                    types.KeyboardButton("Выключить анти-афк"),
                    types.KeyboardButton("Назад в главное меню"),
                )
                await state.bot.send_message(
                    allowed_chat_id, "Настройки анти-афк", reply_markup=markup
                )

            elif text == "Настройки авто-рулетки":
                markup.add(
                    types.KeyboardButton("Включить авто-рулетку"),
                    types.KeyboardButton("Выключить авто-рулетку"),
                    types.KeyboardButton("Назад в главное меню"),
                )
                await state.bot.send_message(
                    allowed_chat_id, "Настройки авто-рулетки", reply_markup=markup
                )

            elif text == "Настройки авто-лотереи":
                markup.add(
                    types.KeyboardButton("Включить авто-лотерею"),
                    types.KeyboardButton("Выключить авто-лотерею"),
                    types.KeyboardButton("Назад в главное меню"),
                )
                await state.bot.send_message(
                    allowed_chat_id, "Настройки авто-лотереи", reply_markup=markup
                )

            # ── Anti-AFK ────────────────────────────────────────────────
            elif text == "Включить анти-афк":
                state.antiafk_enabled = True
                asyncio.create_task(antiafk({"chat": {"id": allowed_chat_id}}))
                await state.bot.send_message(allowed_chat_id, "Анти-афк включен")

            elif text == "Выключить анти-афк":
                state.antiafk_enabled = False
                await state.bot.send_message(allowed_chat_id, "Анти-афк выключен")

            # ── Auto-roulette ───────────────────────────────────────────
            elif text == "Включить авто-рулетку":
                state.autoroulette_enabled = True
                asyncio.create_task(
                    roulette({"chat": {"id": allowed_chat_id}}, auto=True)
                )
                await state.bot.send_message(allowed_chat_id, "Авто-рулетка запущена")

            elif text == "Выключить авто-рулетку":
                state.autoroulette_enabled = False
                await state.bot.send_message(allowed_chat_id, "Авто-рулетка выключена")

            # ── Auto-lottery ────────────────────────────────────────────
            elif text == "Включить авто-лотерею":
                state.autolottery_enabled = True
                asyncio.create_task(
                    lottery({"chat": {"id": allowed_chat_id}}, auto=True)
                )
                await state.bot.send_message(allowed_chat_id, "Авто-лотерея запущена")

            elif text == "Выключить авто-лотерею":
                state.autolottery_enabled = False
                await state.bot.send_message(allowed_chat_id, "Авто-лотерея выключена")

            # ── Single actions ──────────────────────────────────────────
            elif text == "Прокрутить рулетку":
                if "roulette" not in state.coords_data:
                    await state.bot.send_message(
                        allowed_chat_id,
                        "Ошибка: координаты рулетки не найдены. Запишите их сначала.",
                    )
                    return
                required = ["casino_coords", "roulette_coords", "roulettebtn_coords"]
                missing = [
                    k for k in required
                    if not state.coords_data["roulette"].get(k, {}).get("X", 0)
                ]
                if missing:
                    await state.bot.send_message(
                        allowed_chat_id,
                        "Ошибка: не все координаты рулетки установлены. "
                        f"Отсутствуют: {', '.join(missing)}",
                    )
                    return
                await state.bot.send_message(allowed_chat_id, "Прокручиваю рулетку...")
                await roulette({"chat": {"id": allowed_chat_id}})

            elif text == "Купить лотерейный билет":
                await state.bot.send_message(allowed_chat_id, "Покупаю билет...")
                await lottery({"chat": {"id": allowed_chat_id}})

            elif text == "Сделать скриншот экрана":
                await state.bot.send_message(allowed_chat_id, "Отправляю скриншот...")
                await take_screenshot({"chat": {"id": allowed_chat_id}})

            elif text == "Запустить игру":
                await state.bot.send_message(allowed_chat_id, "Запускаю игру...")
                await open_game({"chat": {"id": allowed_chat_id}})

            elif text == "Перезапустить игру":
                await state.bot.send_message(allowed_chat_id, "Перезапускаю игру...")
                try:
                    subprocess.run(["taskkill", "/F", "/IM", "gta5.exe"], check=True)
                    await state.bot.send_message(allowed_chat_id, "Процесс игры закрыт")
                    await open_game({"chat": {"id": allowed_chat_id}})
                except subprocess.CalledProcessError:
                    await state.bot.send_message(allowed_chat_id, "Процесс игры не найден")
                    logger.error("RAGE MP не найден")

            elif text == "Переподключиться к серверу":
                await state.bot.send_message(allowed_chat_id, "Переподключаюсь...")
                await rec_to_serv({"chat": {"id": allowed_chat_id}})

            elif text == "Перезагрузить скрипт":
                await state.bot.send_message(allowed_chat_id, "Перезагружаю скрипт...")
                logger.info("Команда 'Перезагрузить скрипт' получена, инициирую перезагрузку")
                restart_script()

            elif text == "Выключить ПК":
                await state.bot.send_message(allowed_chat_id, "Выключаю ПК...")
                os.system("shutdown /s /t 0")

            elif text == "Перезагрузить ПК":
                await state.bot.send_message(allowed_chat_id, "Перезагружаю ПК...")
                os.system("shutdown /r /t 0")

            elif text == "Показать статистику":
                await state.bot.send_message(allowed_chat_id, "Генерирую статистику...")
                await send_stats(message)

            elif text == "Назад в главное меню":
                await send_welcome(message)

        except Exception as e:
            logger.error(f"Ошибка в handle_text: {e}")
            await state.bot.send_message(allowed_chat_id, f"Ошибка: {e}")


# ── Coordinate recording helper ───────────────────────────────────────────
async def _handle_record_coord(text: str, allowed_chat_id: int, message) -> None:
    """Record a single coordinate from the coordinate-sub-menu flow."""
    from automation import init_coords, record_coordinates

    coord_map: Dict[str, tuple] = {
        "Казик": ("roulette", "casino_coords", CoordStates.roulette_casino),
        "Рулетка в приложении": ("roulette", "roulette_coords", CoordStates.roulette_app),
        "Кнопка прокрута": ("roulette", "roulettebtn_coords", CoordStates.roulette_button),
        "Приложение": ("lottery", "lottery_coords", CoordStates.lottery_app),
        "Кнопка покупки": ("lottery", "lotterybtn_coords", CoordStates.lottery_button),
    }

    if text not in coord_map:
        logger.error(f"Команда {text} не найдена в coord_map")
        return

    category, key, _state_name = coord_map[text]
    logger.debug(f"category={category}, key={key}")

    # Ensure coords_data is fresh
    init_coords()

    # Set bot state (for potential future use)
    try:
        state.bot.set_state(message.from_user.id, str(_state_name), allowed_chat_id)
    except Exception as e:
        logger.error(f"Ошибка при установке состояния: {e}")

    await state.bot.send_message(
        allowed_chat_id,
        f"Переместите мышь в нужную позицию для '{text}' и подождите 5 секунд",
        reply_markup=types.ReplyKeyboardMarkup(resize_keyboard=True).add(
            types.KeyboardButton("Назад в главное меню")
        ),
    )

    coords = record_coordinates(text)
    if coords["X"] == 0 and coords["Y"] == 0:
        await state.bot.send_message(
            allowed_chat_id,
            f"Ошибка: координаты не получены для '{text}', попробуйте снова",
        )
        state.bot.delete_state(message.from_user.id, allowed_chat_id)
        return

    # Update in-memory structure
    if category not in state.coords_data:
        state.coords_data[category] = {}
    state.coords_data[category][key] = coords

    # Persist immediately
    import config as cfg
    cfg.save_json(cfg.get_config()["data_files"]["coords"], state.coords_data)

    await state.bot.send_message(
        allowed_chat_id,
        f"Координаты для '{text}' записаны: X={coords['X']}, Y={coords['Y']}",
    )
    state.bot.delete_state(message.from_user.id, allowed_chat_id)

    # Return to main menu (inline to avoid circular import)
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    buttons = [
        "Настройки анти-афк", "Прокрутить рулетку", "Настройки авто-рулетки",
        "Купить лотерейный билет", "Настройки авто-лотереи", "Сделать скриншот экрана",
        "Запустить игру", "Перезапустить игру", "Переподключиться к серверу",
        "Перезагрузить скрипт", "Выключить ПК", "Перезагрузить ПК", "Показать статистику",
        "[ВАЖНО] Запись координат",
    ]
    for i in range(0, len(buttons), 2):
        markup.add(*[types.KeyboardButton(b) for b in buttons[i:i+2]])

    CONFIG = cfg.get_config()
    active_count = get_active_users_count()
    await state.bot.send_message(
        allowed_chat_id,
        f"Привет! Это бот Blessware\n"
        f"Версия: {CONFIG['version']}\n"
        f"Поддержка: @blesswaresup\n"
        f"Активных пользователей: {active_count}",
        reply_markup=markup,
    )


# ── Stats display ─────────────────────────────────────────────────────────
async def send_stats(message) -> None:
    """
    Handle both the initial "показать статистику" message (offers period picker)
    and the callback_query from the period picker (generates & sends chart).
    """
    allowed_chat_id = cfg.get_config().get("allowed_chat_id")
    if not allowed_chat_id:
        logger.error("allowed_chat_id не установлен")
        return

    # ── Initial request: show period picker ────────────────────────────────
    if isinstance(message, types.Message):
        current_chat_id = message.chat.id
        if current_chat_id != allowed_chat_id:
            return

        if message.text and "показать статистику" in message.text.lower():
            markup = types.InlineKeyboardMarkup()
            markup.row(
                types.InlineKeyboardButton("Дневная", callback_data="stats_day"),
                types.InlineKeyboardButton("Недельная", callback_data="stats_week"),
                types.InlineKeyboardButton("Месячная", callback_data="stats_month"),
            )
            await state.bot.send_message(
                allowed_chat_id, "Выберите период статистики:", reply_markup=markup
            )
        return

    # ── CallbackQuery: generate + send chart ───────────────────────────────
    if isinstance(message, types.CallbackQuery):
        call = message
        period = call.data.replace("stats_", "")
        if period not in ("day", "week", "month"):
            await state.bot.answer_callback_query(call.id, "Неверный период!")
            return

        logger.debug(f"Генерация статистики для chat_id={allowed_chat_id}, period={period}")

        # Fetch stats
        stats = await get_stats(call.message.chat.id, period=period)
        if not stats:
            logger.error("Нет данных для отображения статистики")
            await state.bot.send_message(
                allowed_chat_id, f"Нет данных для отображения статистики за период {period}"
            )
            await state.bot.answer_callback_query(call.id)
            return

        period_labels = {"day": "Ежедневно", "week": "Еженедельно", "month": "Ежемесячно"}
        period_text = period_labels.get(period, period)

        # Try image first, fallback to text
        image_path = await generate_stats_image(call.message.chat.id, period=period)

        if image_path and os.path.exists(image_path):
            logger.debug(f"Отправка изображения: {image_path}")
            caption = (
                f"📊 Статистика использования Blessware ({period_text})\n\n"
                f"📢 Основной канал Blessware: @blesspub\n"
                f"👨‍💻 Поддержка: @blesswaresup"
            )
            with open(image_path, "rb") as photo:
                await state.bot.send_photo(allowed_chat_id, photo, caption=caption)
            os.remove(image_path)
            logger.info("График статистики отправлен")
        else:
            # Text fallback
            lines = [
                f"📊 Статистика использования Blessware ({period_text})",
                "",
                "📢 Основной канал Blessware: @blesspub",
                "👨‍💻 Поддержка: @blesswaresup",
                "",
                "```markdown",
                f"{'Действие':<12} {'Успешно':<8} {'Неудачно':<8}",
                "-" * 28,
            ]
            for action, data in stats.items():
                lines.append(
                    f"{action.capitalize():<12} {data.get('success', 0):<8} {data.get('failed', 0):<8}"
                )
            lines.append("```")
            await state.bot.send_message(
                allowed_chat_id, "\n".join(lines), parse_mode="MarkdownV2"
            )
            logger.error("Не удалось сгенерировать изображение, отправлен текстовый отчёт")

        await state.bot.answer_callback_query(call.id)
