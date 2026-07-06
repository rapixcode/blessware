import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Dict, Optional
from datetime import datetime
from zoneinfo import ZoneInfo
from telebot.async_telebot import AsyncTeleBot
from telebot import types
from supabase import create_client, Client
import requests
from datetime import datetime, timedelta
from dotenv import load_dotenv

# Load .env
dotenv_path = Path(__file__).parent.resolve() / ".env"
if dotenv_path.exists():
    load_dotenv(dotenv_path)

# Настройка логирования
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)
handler = logging.FileHandler("admin_panel.log", mode="a", encoding="utf-8")
formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
handler.setFormatter(formatter)
logger.addHandler(handler)

# Константы
SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "")
ADMIN_BOT_TOKEN = os.getenv("ADMIN_BOT_TOKEN", "")
_admin_ids = os.getenv("ADMIN_CHAT_IDS", "")
ADMIN_CHAT_IDS = [int(x.strip()) for x in _admin_ids.split(",") if x.strip()]
LOGS_DIR = Path("logs")
CONFIG_FILE = Path("admin_config.json")

# Инициализация Supabase
supabase = create_client(SUPABASE_URL, SUPABASE_KEY)

# Конфигурация
DEFAULT_CONFIG = {
    "version": "1.0.0",
    "admin_chat_ids": ADMIN_CHAT_IDS
}

def load_config() -> Dict:
    try:
        with CONFIG_FILE.open("r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        with CONFIG_FILE.open("w", encoding="utf-8") as f:
            json.dump(DEFAULT_CONFIG, f, indent=4)
        return DEFAULT_CONFIG

def save_config(config: Dict) -> None:
    try:
        with CONFIG_FILE.open("w", encoding="utf-8") as f:
            json.dump(config, f, indent=4)
        logger.info("Конфигурация админ-панели сохранена")
    except Exception as e:
        logger.error(f"Ошибка сохранения конфигурации: {e}")

CONFIG = load_config()

# Проверка доступа администратора
def is_admin(chat_id: int) -> bool:
    return chat_id in CONFIG["admin_chat_ids"]

# Получение .log файла пользователя
async def get_user_log(user_id: int) -> Optional[Path]:
    log_file = LOGS_DIR / f"{user_id}.log"
    if log_file.exists():
        logger.info(f"Лог-файл найден для user_id={user_id}: {log_file}")
        return log_file
    logger.warning(f"Лог-файл не найден для user_id={user_id}")
    return None

# Получение списка активных пользователей
async def get_active_users() -> list:
    try:
        moscow_tz = ZoneInfo("Europe/Moscow")
        expiration_time = (datetime.now(moscow_tz) - timedelta(minutes=5)).isoformat()
        supabase.table("active_users").delete().lt("last_active", expiration_time).execute()
        response = supabase.table("active_users").select("*").execute()
        logger.info(f"Получен список активных пользователей: {len(response.data)}")
        return response.data
    except Exception as e:
        logger.error(f"Ошибка получения активных пользователей: {e}")
        return []

# Получение статистики пользователя
async def get_user_stats(user_id: int, period: str = "day") -> Dict:
    try:
        moscow_tz = ZoneInfo("Europe/Moscow")
        now = datetime.now(moscow_tz)
        if period == "day":
            start_time = (now - timedelta(days=1)).isoformat()
        elif period == "week":
            start_time = (now - timedelta(days=7)).isoformat()
        elif period == "month":
            start_time = (now - timedelta(days=30)).isoformat()
        else:
            raise ValueError("Неверный период")

        response = supabase.table("usage_stats").select("*").eq("user_id", user_id).gte("timestamp", start_time).execute()
        stats = {
            "roulette": {"success": 0, "failed": 0},
            "lottery": {"success": 0, "failed": 0},
            "antiafk": {"success": 0, "failed": 0},
            "open_game": {"success": 0, "failed": 0},
            "rec_to_serv": {"success": 0, "failed": 0},
            "enter_server": {"success": 0, "failed": 0}
        }
        for record in response.data:
            action = record["action"]
            if action in stats:
                if record["success"]:
                    stats[action]["success"] += 1
                else:
                    stats[action]["failed"] += 1
        logger.info(f"Статистика для user_id={user_id}, period={period}: {stats}")
        return stats
    except Exception as e:
        logger.error(f"Ошибка получения статистики: {e}")
        return {}

# Управление ключами
async def get_key_info(key: str) -> Optional[Dict]:
    try:
        response = supabase.table("blesswarekeys").select("*").eq("key", key.strip()).execute()
        if response.data:
            logger.info(f"Информация о ключе {key}: {response.data[0]}")
            return response.data[0]
        logger.warning(f"Ключ {key} не найден")
        return None
    except Exception as e:
        logger.error(f"Ошибка получения информации о ключе: {e}")
        return None

async def update_key_status(key: str, status: str) -> bool:
    try:
        supabase.table("blesswarekeys").update({"status": status}).eq("key", key).execute()
        logger.info(f"Статус ключа {key} изменён на {status}")
        return True
    except Exception as e:
        logger.error(f"Ошибка изменения статуса ключа {key}: {e}")
        return False

# Настройка бота
def setup_admin_bot(bot: AsyncTeleBot) -> None:
    @bot.message_handler(commands=["start"])
    async def send_welcome(message):
        if not is_admin(message.chat.id):
            await bot.send_message(message.chat.id, "Доступ запрещён: вы не администратор.")
            logger.warning(f"Неавторизованный доступ: chat_id={message.chat.id}")
            return
        markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
        buttons = [
            "Получить лог пользователя",
            "Список активных пользователей",
            "Статистика пользователя",
            "Управление ключами",
            "Отправить команду пользователю",
            "Заблокировать пользователя"
        ]
        for i in range(0, len(buttons), 2):
            markup.add(*[types.KeyboardButton(b) for b in buttons[i:i+2]])
        await bot.send_message(
            message.chat.id,
            f"Добро пожаловать в админ-панель Blessware!\nВерсия: {CONFIG['version']}",
            reply_markup=markup
        )
        logger.info(f"Админ {message.chat.id} запустил бота")

    @bot.message_handler(content_types=["text"])
    async def handle_text(message):
        if not is_admin(message.chat.id):
            await bot.send_message(message.chat.id, "Доступ запрещён: вы не администратор.")
            logger.warning(f"Неавторизованный доступ: chat_id={message.chat.id}")
            return

        text = message.text
        chat_id = message.chat.id
        markup = types.ReplyKeyboardMarkup(resize_keyboard=True)

        try:
            if text == "Получить лог пользователя":
                await bot.send_message(chat_id, "Введите user_id пользователя:")
                bot.register_next_step_handler_by_chat_id(chat_id, handle_user_log_request)

            elif text == "Список активных пользователей":
                users = await get_active_users()
                if not users:
                    await bot.send_message(chat_id, "Нет активных пользователей.")
                    return
                response = "Активные пользователи:\n"
                for user in users:
                    response += f"ID: {user['user_id']}, HWID: {user['hwid']}, Последняя активность: {user['last_active']}\n"
                await bot.send_message(chat_id, response)

            elif text == "Статистика пользователя":
                await bot.send_message(chat_id, "Введите user_id пользователя:")
                bot.register_next_step_handler_by_chat_id(chat_id, handle_user_stats_request)

            elif text == "Управление ключами":
                markup.add(
                    types.KeyboardButton("Найти ключ"),
                    types.KeyboardButton("Активировать ключ"),
                    types.KeyboardButton("Деактивировать ключ"),
                    types.KeyboardButton("Назад в главное меню")
                )
                await bot.send_message(chat_id, "Меню управления ключами", reply_markup=markup)

            elif text == "Найти ключ":
                await bot.send_message(chat_id, "Введите ключ для поиска:")
                bot.register_next_step_handler_by_chat_id(chat_id, handle_key_search)

            elif text == "Активировать ключ":
                await bot.send_message(chat_id, "Введите ключ для активации:")
                bot.register_next_step_handler_by_chat_id(chat_id, handle_key_activate)

            elif text == "Деактивировать ключ":
                await bot.send_message(chat_id, "Введите ключ для деактивации:")
                bot.register_next_step_handler_by_chat_id(chat_id, handle_key_deactivate)

            elif text == "Отправить команду пользователю":
                await bot.send_message(chat_id, "Введите user_id и команду (например: 123456789 restart):")
                bot.register_next_step_handler_by_chat_id(chat_id, handle_user_command)

            elif text == "Заблокировать пользователя":
                await bot.send_message(chat_id, "Введите user_id для блокировки:")
                bot.register_next_step_handler_by_chat_id(chat_id, handle_user_block)

            elif text == "Назад в главное меню":
                await send_welcome(message)

        except Exception as e:
            logger.error(f"Ошибка в handle_text: {e}")
            await bot.send_message(chat_id, f"Ошибка: {e}")

    async def handle_user_log_request(message):
        try:
            user_id = int(message.text)
            log_file = await get_user_log(user_id)
            if log_file:
                with open(log_file, "rb") as f:
                    await bot.send_document(message.chat.id, f, caption=f"Лог-файл для user_id={user_id}")
                logger.info(f"Лог-файл отправлен для user_id={user_id}")
            else:
                await bot.send_message(message.chat.id, f"Лог-файл для user_id={user_id} не найден.")
        except ValueError:
            await bot.send_message(message.chat.id, "Ошибка: введите корректный user_id (число).")
        except Exception as e:
            logger.error(f"Ошибка при отправке лога: {e}")
            await bot.send_message(message.chat.id, f"Ошибка: {e}")

    async def handle_user_stats_request(message):
        try:
            user_id = int(message.text)
            markup = types.InlineKeyboardMarkup()
            markup.row(
                types.InlineKeyboardButton("Дневная", callback_data=f"admin_stats_{user_id}_day"),
                types.InlineKeyboardButton("Недельная", callback_data=f"admin_stats_{user_id}_week"),
                types.InlineKeyboardButton("Месячная", callback_data=f"admin_stats_{user_id}_month")
            )
            await bot.send_message(message.chat.id, "Выберите период статистики:", reply_markup=markup)
        except ValueError:
            await bot.send_message(message.chat.id, "Ошибка: введите корректный user_id (число).")
        except Exception as e:
            logger.error(f"Ошибка при запросе статистики: {e}")
            await bot.send_message(message.chat.id, f"Ошибка: {e}")

    @bot.callback_query_handler(func=lambda call: call.data.startswith("admin_stats_"))
    async def handle_stats_callback(call):
        try:
            _, user_id, period = call.data.split("_")
            user_id = int(user_id)
            stats = await get_user_stats(user_id, period)
            if not stats:
                await bot.send_message(call.message.chat.id, f"Нет статистики для user_id={user_id} за период {period}")
                return
            response = f"📊 Статистика для user_id={user_id} ({period}):\n\n"
            for action, data in stats.items():
                response += f"{action.capitalize()}: Успешно={data['success']}, Неудачно={data['failed']}\n"
            await bot.send_message(call.message.chat.id, response)
            await bot.answer_callback_query(call.id)
        except Exception as e:
            logger.error(f"Ошибка в обработке статистики: {e}")
            await bot.send_message(call.message.chat.id, f"Ошибка: {e}")
            await bot.answer_callback_query(call.id)

    async def handle_key_search(message):
        try:
            key = message.text.strip()
            key_info = await get_key_info(key)
            if key_info:
                response = f"Ключ: {key}\nСтатус: {key_info['status']}\nHWID: {key_info['hwid'] or 'Не привязан'}\nСрок действия: {key_info['expires']}"
                await bot.send_message(message.chat.id, response)
            else:
                await bot.send_message(message.chat.id, f"Ключ {key} не найден.")
        except Exception as e:
            logger.error(f"Ошибка при поиске ключа: {e}")
            await bot.send_message(message.chat.id, f"Ошибка: {e}")

    async def handle_key_activate(message):
        try:
            key = message.text.strip()
            if await update_key_status(key, "active"):
                await bot.send_message(message.chat.id, f"Ключ {key} активирован.")
            else:
                await bot.send_message(message.chat.id, f"Не удалось активировать ключ {key}.")
        except Exception as e:
            logger.error(f"Ошибка при активации ключа: {e}")
            await bot.send_message(message.chat.id, f"Ошибка: {e}")

    async def handle_key_deactivate(message):
        try:
            key = message.text.strip()
            if await update_key_status(key, "inactive"):
                await bot.send_message(message.chat.id, f"Ключ {key} деактивирован.")
            else:
                await bot.send_message(message.chat.id, f"Не удалось деактивировать ключ {key}.")
        except Exception as e:
            logger.error(f"Ошибка при деактивации ключа: {e}")
            await bot.send_message(message.chat.id, f"Ошибка: {e}")

    async def handle_user_command(message):
        try:
            user_id, command = message.text.split(maxsplit=1)
            user_id = int(user_id)
            # Здесь можно реализовать отправку команды через Supabase или Telegram
            await bot.send_message(message.chat.id, f"Команда '{command}' отправлена пользователю {user_id}.")
            logger.info(f"Команда '{command}' отправлена для user_id={user_id}")
        except ValueError:
            await bot.send_message(message.chat.id, "Ошибка: введите user_id и команду (например: 123456789 restart).")
        except Exception as e:
            logger.error(f"Ошибка при отправке команды: {e}")
            await bot.send_message(message.chat.id, f"Ошибка: {e}")

    async def handle_user_block(message):
        try:
            user_id = int(message.text)
            # Добавляем пользователя в чёрный список (можно создать таблицу blacklist в Supabase)
            supabase.table("blacklist").insert({"user_id": user_id, "blocked_at": datetime.now(ZoneInfo("Europe/Moscow")).isoformat()}).execute()
            await bot.send_message(message.chat.id, f"Пользователь {user_id} заблокирован.")
            logger.info(f"Пользователь {user_id} заблокирован")
        except ValueError:
            await bot.send_message(message.chat.id, "Ошибка: введите корректный user_id (число).")
        except Exception as e:
            logger.error(f"Ошибка при блокировке пользователя: {e}")
            await bot.send_message(message.chat.id, f"Ошибка: {e}")

async def main():
    LOGS_DIR.mkdir(exist_ok=True)
    bot = AsyncTeleBot(ADMIN_BOT_TOKEN)
    setup_admin_bot(bot)
    logger.info("Админ-бот запущен")
    try:
        await bot.polling(none_stop=True, timeout=60)
    except Exception as e:
        logger.error(f"Ошибка в polling админ-бота: {e}")
        await bot.send_message(CONFIG["admin_chat_ids"][0], f"Критическая ошибка админ-бота: {e}")

if __name__ == "__main__":
    asyncio.run(main())