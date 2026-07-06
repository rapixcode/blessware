"""
Supabase database operations for Blessware.
Key validation, usage statistics, active-user tracking.
"""
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Optional
from zoneinfo import ZoneInfo

from supabase import Client, create_client

from config import SUPABASE_URL, SUPABASE_KEY, ADMIN_CHAT_ID
from logger_setup import logger

_PROJECT_DIR = Path(__file__).parent.resolve()

# Singleton client
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

# ── HWID ───────────────────────────────────────────────────────────────────
def get_hwid() -> Optional[str]:
    """Read machine HWID via PowerShell."""
    import subprocess

    try:
        command = (
            'powershell -command "Get-CimInstance Win32_ComputerSystemProduct '
            '| Select-Object -ExpandProperty UUID"'
        )
        result = subprocess.check_output(command, shell=True, stderr=subprocess.PIPE, text=True)
        hwid = result.strip()
        if not hwid:
            logger.error("HWID не найден (пустой результат)")
            return None
        logger.info("HWID успешно получен")
        return hwid
    except subprocess.CalledProcessError as e:
        logger.error(f"Ошибка выполнения команды PowerShell: {e.stderr}")
        return None
    except Exception as e:
        logger.error(f"Неизвестная ошибка при получении HWID: {e}")
        return None


# ── Key validation ─────────────────────────────────────────────────────────
async def check_key(key: str) -> Dict:
    """
    Validate a license key against Supabase.

    * Checks key exists and is active
    * Checks expiration
    * Binds HWID on first use
    * Rejects HWID mismatch (and notifies admin)
    """
    from datetime import datetime as dt
    from zoneinfo import ZoneInfo

    try:
        response = supabase.table("blesswarekeys").select("*").eq("key", key.strip()).execute()
        if not response.data:
            return {"status": False, "message": "Ключ не найден"}

        key_data = response.data[0]
        if key_data["status"] != "active":
            return {"status": False, "message": "Ключ неактивен"}

        moscow_tz = ZoneInfo("Europe/Moscow")
        expires_date = datetime.strptime(key_data["expires"], "%Y-%m-%dT%H:%M:%S").date()
        current_date = datetime.now(moscow_tz).date()
        if current_date > expires_date:
            supabase.table("blesswarekeys").update({"status": "expired"}).eq("key", key).execute()
            return {"status": False, "message": "Срок действия ключа истек"}

        current_hwid = get_hwid()
        if not current_hwid:
            return {"status": False, "message": "Не удалось получить HWID"}

        saved_hwid = key_data["hwid"]
        if not saved_hwid:
            supabase.table("blesswarekeys").update({"hwid": current_hwid}).eq("key", key).execute()
            logger.info("HWID привязан к ключу")
        elif current_hwid != saved_hwid:
            # Notify admin about HWID mismatch
            try:
                admin_bot_token = __import__("config").BOT2_TOKEN
                from telebot.async_telebot import AsyncTeleBot

                tmp_bot = AsyncTeleBot(admin_bot_token)
                await tmp_bot.send_message(
                    ADMIN_CHAT_ID,
                    f"{datetime.now(moscow_tz):%Y-%m-%d %H:%M:%S} [BLESSWARE]\n"
                    f"HWID НЕ СОВПАДАЕТ\n"
                    f"Ключ: {key}\n"
                    f"Сохраненный: {saved_hwid}\n"
                    f"Текущий: {current_hwid}",
                )
            except Exception as e:
                logger.error(f"Ошибка отправки в Telegram: {e}")
            return {"status": False, "message": "HWID не совпадает -> t.me/rapixdoto"}

        return {"status": True, "message": "Доступ разрешен"}
    except Exception as e:
        logger.error(f"Ошибка проверки ключа: {e}")
        return {"status": False, "message": f"Ошибка: {e}"}


# ── Active users ───────────────────────────────────────────────────────────
def update_active_user(user_id: int, hwid: str) -> None:
    """Upsert an active-user heartbeat."""
    try:
        moscow_tz = ZoneInfo("Europe/Moscow")
        supabase.table("active_users").upsert(
            {
                "user_id": user_id,
                "hwid": hwid,
                "last_active": datetime.now(moscow_tz).isoformat(),
            }
        ).execute()
        logger.info(f"Активный пользователь обновлен: user_id={user_id}, hwid={hwid}")
    except Exception as e:
        logger.error(f"Ошибка при обновлении активного пользователя: {e}")


def remove_active_user(user_id: int) -> None:
    """Remove user from active-users table."""
    try:
        supabase.table("active_users").delete().eq("user_id", user_id).execute()
        logger.info(f"Пользователь удален из активных: user_id={user_id}")
    except Exception as e:
        logger.error(f"Ошибка при удалении активного пользователя: {e}")


def get_active_users_count() -> int:
    """
    Purge stale entries (>5 min) and return current active-user count.
    """
    try:
        moscow_tz = ZoneInfo("Europe/Moscow")
        expiration_time = (datetime.now(moscow_tz) - timedelta(minutes=5)).isoformat()
        supabase.table("active_users").delete().lt("last_active", expiration_time).execute()

        response = supabase.table("active_users").select("user_id", count="exact").execute()
        count = response.count if response.count is not None else 0
        logger.info(f"Количество активных пользователей: {count}")
        return count
    except Exception as e:
        logger.error(f"Ошибка при подсчете активных пользователей: {e}")
        return 0


# ── Usage stats ────────────────────────────────────────────────────────────
async def log_action(
    user_id: int, action: str, success: bool, details: Dict = None
) -> None:
    """Record a usage-statistics entry."""
    try:
        moscow_tz = ZoneInfo("Europe/Moscow")
        data = {
            "user_id": user_id,
            "action": action,
            "timestamp": datetime.now(moscow_tz).isoformat(),
            "success": success,
            "details": details or {},
        }
        logger.debug(f"Попытка записи в базу данных: {data}")
        response = supabase.table("usage_stats").insert(data).execute()
        logger.info(
            f"Статистика записана: action={action}, user_id={user_id}, "
            f"success={success}, response={response}"
        )
    except Exception as e:
        logger.error(f"Ошибка записи статистики в Supabase: {e}, данные: {data}")


async def get_stats(user_id: int, period: str = "day") -> Dict:
    """Aggregate usage stats for *user_id* over the given period."""
    try:
        moscow_tz = ZoneInfo("Europe/Moscow")
        now = datetime.now(moscow_tz)
        period_map = {"day": 1, "week": 7, "month": 30}
        days = period_map.get(period)
        if days is None:
            raise ValueError(f"Invalid period: {period}")
        start_time = (now - timedelta(days=days)).isoformat()

        response = (
            supabase.table("usage_stats")
            .select("*")
            .eq("user_id", user_id)
            .gte("timestamp", start_time)
            .execute()
        )

        stats = {
            "roulette": {"success": 0, "failed": 0},
            "lottery": {"success": 0, "failed": 0},
            "antiafk": {"success": 0, "failed": 0},
            "open_game": {"success": 0, "failed": 0},
            "rec_to_serv": {"success": 0, "failed": 0},
            "enter_server": {"success": 0, "failed": 0},
        }
        for record in response.data:
            action = record.get("action")
            if action in stats:
                if record.get("success"):
                    stats[action]["success"] += 1
                else:
                    stats[action]["failed"] += 1

        logger.info(f"Статистика для user_id={user_id}, period={period}: {stats}")
        return stats
    except Exception as e:
        logger.error(f"Ошибка получения статистики: {e}")
        return {}


async def clean_old_stats() -> None:
    """Delete usage-stats entries older than 30 days."""
    try:
        moscow_tz = ZoneInfo("Europe/Moscow")
        expiration_time = (datetime.now(moscow_tz) - timedelta(days=30)).isoformat()
        supabase.table("usage_stats").delete().lt("timestamp", expiration_time).execute()
        logger.info("Старые записи статистики удалены")
    except Exception as e:
        logger.error(f"Ошибка очистки статистики: {e}")


# ── Stats image ────────────────────────────────────────────────────────────
async def generate_stats_image(user_id: int, period: str = "day") -> Optional[str]:
    """Build a bar-chart PNG for usage stats and return its file path."""
    try:
        logger.debug(f"Начало генерации статистики для user_id={user_id}, period={period}")
        stats = await get_stats(user_id, period)
        if not stats:
            logger.error("Не удалось получить статистику для генерации графика")
            return None

        labels = [
            "Рулетка", "Лотерея", "Анти-АФК",
            "Открытие игры", "Переподключение", "Вход на сервер",
        ]
        success_data = [
            stats.get("roulette", {}).get("success", 0) or 0,
            stats.get("lottery", {}).get("success", 0) or 0,
            stats.get("antiafk", {}).get("success", 0) or 0,
            stats.get("open_game", {}).get("success", 0) or 0,
            stats.get("rec_to_serv", {}).get("success", 0) or 0,
            stats.get("enter_server", {}).get("success", 0) or 0,
        ]
        failed_data = [
            stats.get("roulette", {}).get("failed", 0) or 0,
            stats.get("lottery", {}).get("failed", 0) or 0,
            stats.get("antiafk", {}).get("failed", 0) or 0,
            stats.get("open_game", {}).get("failed", 0) or 0,
            stats.get("rec_to_serv", {}).get("failed", 0) or 0,
            stats.get("enter_server", {}).get("failed", 0) or 0,
        ]

        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        x = range(len(labels))
        width = 0.35

        fig, ax = plt.subplots(figsize=(10, 6), facecolor="#f0f0f0")
        bars1 = ax.bar(
            [i - width / 2 for i in x],
            success_data,
            width,
            label="Успешно",
            color="#4bc0c0",
            edgecolor="black",
        )
        bars2 = ax.bar(
            [i + width / 2 for i in x],
            failed_data,
            width,
            label="Неудачно",
            color="#ff6384",
            edgecolor="black",
        )

        ax.set_xlabel("Действия", fontsize=12, fontweight="bold")
        ax.set_ylabel("Количество", fontsize=12, fontweight="bold")
        ax.set_title("Статистика использования Blessware", fontsize=16, pad=15, fontweight="bold")
        ax.set_xticks(x)
        ax.set_xticklabels(labels, rotation=45, ha="right", fontsize=10)
        ax.legend(fontsize=10, frameon=True, facecolor="#ffffff", edgecolor="black")
        ax.grid(True, linestyle="--", alpha=0.7, zorder=0)

        for bars in (bars1, bars2):
            for bar in bars:
                height = bar.get_height()
                ax.text(
                    bar.get_x() + bar.get_width() / 2,
                    height + 0.5,
                    f"{int(height)}",
                    ha="center",
                    va="bottom",
                    fontsize=10,
                )

        ax.set_ylim(0, max(max(success_data), max(failed_data)) * 1.2)

        plt.tight_layout()

        output_image = str(_PROJECT_DIR / "stats.png")
        plt.savefig(output_image, dpi=150, bbox_inches="tight", facecolor="#f0f0f0")
        plt.close(fig)

        if not os.path.exists(output_image):
            logger.error("Не удалось сохранить график")
            return None

        logger.info(f"График статистики создан: {output_image}")
        return output_image
    except Exception as e:
        logger.error(f"Ошибка генерации графика: {e}", exc_info=True)
        return None


