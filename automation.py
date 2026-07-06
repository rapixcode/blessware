"""
Game automation module for Blessware.
Window management, OCR, image matching, and game-action functions.
"""
import asyncio
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, Optional, Tuple

import cv2
import keyboard
import numpy as np
import psutil
import pyautogui
import pytesseract
import requests
import webbrowser
import win32com.client
import win32gui
from PIL import Image, ImageEnhance

import config as cfg
from db import log_action
from logger_setup import logger
from state import state

# ── Screenshot cache (avoids redundant captures within 0.5 s) ─────────────
_screenshot_cache: Dict = {"img": None, "ts": 0.0}
_process_cache: Dict = {"running": False, "ts": 0.0}


def _cached_screenshot() -> Image.Image:
    """Return a cached screenshot if taken within the last 0.5 s."""
    now = time.monotonic()
    if _screenshot_cache["img"] is not None and (now - _screenshot_cache["ts"]) < 0.5:
        return _screenshot_cache["img"]
    img = pyautogui.screenshot()
    _screenshot_cache["img"] = img
    _screenshot_cache["ts"] = now
    return img


# ═══════════════════════════════════════════════════════════════════════════
#  SETUP HELPERS
# ═══════════════════════════════════════════════════════════════════════════

def setup_tesseract() -> bool:
    """Locate Tesseract OCR; download + prompt install if missing."""
    tesseract_path = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    if os.path.exists(tesseract_path):
        pytesseract.pytesseract.tesseract_cmd = tesseract_path
        logger.info(f"Tesseract найден по пути: {tesseract_path}")
        return True

    logger.error(f"Tesseract не найден по пути: {tesseract_path}")
    print("Tesseract не найден. Начинаю загрузку...")
    url = (
        "https://github.com/tesseract-ocr/tesseract/releases/download/5.5.0/"
        "tesseract-ocr-w64-setup-5.5.0.20241111.exe"
    )
    installer = Path("tesseract-installer.exe")

    if download_file(url, installer):
        logger.info("Установщик Tesseract успешно скачан")
        print("Установщик Tesseract скачан. Пожалуйста, установите его и перезапустите программу.")
        try:
            subprocess.run([str(installer)], check=True)
        except subprocess.CalledProcessError as e:
            logger.error(f"Ошибка при запуске установщика Tesseract: {e}")
            print("Ошибка при запуске установщика. Установите Tesseract вручную.")
        installer.unlink(missing_ok=True)
    else:
        logger.error("Не удалось скачать установщик Tesseract")
        print(f"Не удалось скачать Tesseract. Пожалуйста, скачайте и установите его вручную с {url}")
        webbrowser.open(url)
    return False


def create_shortcut(target_path: str, shortcut_path: str, shortcut_name: str) -> bool:
    """Create a Windows .lnk shortcut."""
    try:
        shell = win32com.client.Dispatch("WScript.Shell")
        shortcut = shell.CreateShortCut(os.path.join(shortcut_path, f"{shortcut_name}.lnk"))
        shortcut.TargetPath = target_path
        shortcut.WorkingDirectory = os.path.dirname(target_path)
        shortcut.save()
        return True
    except Exception as e:
        print(f"Ошибка при создании ярлыка: {e}", file=sys.stderr)
        return False


def find_rage_mp_path() -> Optional[str]:
    """Search for RAGE MP updater.exe on common paths and drives."""
    CONFIG = cfg.get_config()
    if CONFIG.get("rage_mp_path") and os.path.exists(CONFIG["rage_mp_path"]):
        return CONFIG["rage_mp_path"]

    common_paths = [
        Path(r"C:\Program Files\RAGEMP"),
        Path(r"C:\Program Files (x86)\RAGEMP"),
        Path(r"C:\RAGEMP"),
        Path(r"D:\RAGEMP"),
        Path(r"E:\RAGEMP"),
    ]
    for path in common_paths:
        updater = path / "updater.exe"
        if updater.is_file():
            CONFIG["rage_mp_path"] = str(updater)
            cfg.save_config(CONFIG)
            logger.info(f"RAGE MP найден: {updater}")
            return str(updater)

    drives = [Path(f"{d}:\\") for d in "CDEFG" if Path(f"{d}:\\").exists()]
    for drive in drives:
        try:
            for updater in drive.rglob("RAGEMP/updater.exe"):
                CONFIG["rage_mp_path"] = str(updater)
                cfg.save_config(CONFIG)
                logger.info(f"RAGE MP найден: {updater}")
                return str(updater)
        except PermissionError:
            logger.warning(f"Нет доступа к диску {drive}")

    logger.error("RAGE MP не найден")
    return None


def update_rage_mp_config() -> str:
    """
    Ensure RAGE MP path is in config and a desktop shortcut exists.
    Returns the shortcut path.
    """
    CONFIG = cfg.get_config()
    if (
        CONFIG.get("rage_mp_path")
        and os.path.exists(CONFIG["rage_mp_path"])
    ):
        return CONFIG["rage_mp_path"]

    rage_mp_path = find_rage_mp_path()
    if not rage_mp_path:
        raise SystemExit("Не удалось найти RAGE MP. Программа завершена.")

    # Try C:\ first, then desktop
    if not create_shortcut(rage_mp_path, "C:\\", "RAGE"):
        desktop = os.path.join(os.path.expanduser("~"), "Desktop")
        if not create_shortcut(rage_mp_path, desktop, "RAGE"):
            raise SystemExit("Не удалось создать ярлык ни в C:\, ни на рабочем столе.")

    CONFIG["rage_mp_path"] = (
        "C:\\RAGE.lnk" if os.path.exists("C:\\RAGE.lnk")
        else os.path.join(os.path.expanduser("~"), "Desktop", "RAGE.lnk")
    )
    cfg.save_config(CONFIG)
    return CONFIG["rage_mp_path"]


# ═══════════════════════════════════════════════════════════════════════════
#  WINDOW / PROCESS HELPERS
# ═══════════════════════════════════════════════════════════════════════════

def is_game_running() -> bool:
    """Check if any GTA5/RAGE MP process is running (with 3 s cache)."""
    now = time.monotonic()
    if now - _process_cache["ts"] < 3:
        return _process_cache["running"]

    targets = {"gta5.exe", "ragemp_v.exe", "rage_mp.exe"}
    for proc in psutil.process_iter(["name"]):
        try:
            if proc.info["name"].lower() in targets:
                _process_cache["running"] = True
                _process_cache["ts"] = now
                return True
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    _process_cache["running"] = False
    _process_cache["ts"] = now
    return False


def is_game_active() -> bool:
    """Check if the GTA 5 RP window is currently in the foreground."""
    hwnd = win32gui.GetForegroundWindow()
    window_title = win32gui.GetWindowText(hwnd)
    if not window_title:
        return False

    window_title = window_title.encode("utf-8", errors="ignore").decode("utf-8", errors="ignore")

    # Normalize Cyrillic lookalikes -> Latin
    replacements = {
        "Е": "E", "М": "M", "Р": "P", "А": "A",
        "а": "a", "е": "e", "р": "p", "у": "y",
    }
    normalized = window_title.strip()
    for cyr, lat in replacements.items():
        normalized = normalized.replace(cyr, lat)
    normalized = " ".join(normalized.split())
    title_lower = normalized.lower()

    keywords = ["rage multiplayer", "rage: multiplayer", "rg multiplayer"]
    active = any(kw in title_lower for kw in keywords)
    if active:
        logger.debug(f"Окно игры активно: '{window_title}'")
    return active


def ensure_game_active() -> bool:
    """Bring the game window to the foreground if the game is running."""
    if not is_game_running():
        logger.warning("Игра не запущена")
        return False
    if is_game_active():
        return True

    logger.warning("Окно игры не в фокусе")
    try:
        hwnd = win32gui.FindWindow(None, "RAGE Multiplayer")
        if hwnd:
            win32gui.SetForegroundWindow(hwnd)
            win32gui.ShowWindow(hwnd, 5)  # SW_SHOW
            logger.info("Окно игры активировано")
            return True
    except Exception as e:
        logger.error(f"Ошибка активации окна игры: {e}")
    return is_game_active()


# ═══════════════════════════════════════════════════════════════════════════
#  COORDINATES
# ═══════════════════════════════════════════════════════════════════════════

def init_coords() -> None:
    """Load saved coordinates from disk into state."""
    default_coords = {
        "roulette": {
            "casino_coords": {"X": 0, "Y": 0},
            "roulette_coords": {"X": 0, "Y": 0},
            "roulettebtn_coords": {"X": 0, "Y": 0},
        },
        "lottery": {
            "lottery_coords": {"X": 0, "Y": 0},
            "lotterybtn_coords": {"X": 0, "Y": 0},
        },
    }
    state.coords_data = cfg.load_json(
        cfg.get_config()["data_files"]["coords"], default_coords
    )
    logger.info(f"Координаты загружены: {state.coords_data}")


def save_coords() -> None:
    """Persist current coordinates to disk."""
    logger.debug(f"Сохранение координат: {state.coords_data}")
    cfg.save_json(cfg.get_config()["data_files"]["coords"], state.coords_data)


def record_coordinates(text: str) -> Dict[str, int]:
    """
    Wait 5 seconds, then record current mouse position.
    Returns {'X': x, 'Y': y}.
    """
    try:
        logger.info(f"Ожидание 5 секунд для позиционирования мыши для '{text}'")
        for i in range(5, 0, -1):
            logger.debug(f"Осталось {i} секунд")
            time.sleep(1)  # This is a sync helper, sleep is OK
        x, y = pyautogui.position()
        if x == 0 and y == 0:
            logger.warning(f"Получены нулевые координаты для {text}")
        else:
            logger.info(f"Записаны координаты для {text}: X={x}, Y={y}")
        return {"X": x, "Y": y}
    except Exception as e:
        logger.error(f"Ошибка в record_coordinates для {text}: {type(e).__name__}: {e}")
        return {"X": 0, "Y": 0}


# ═══════════════════════════════════════════════════════════════════════════
#  IMAGE / TEXT RECOGNITION
# ═══════════════════════════════════════════════════════════════════════════

async def find_image_on_screen(
    template_path: str, threshold: float = 0.6
) -> Optional[Tuple[int, int]]:
    """Search for *template_path* on the screen via OpenCV template matching."""
    try:
        logger.debug(f"Поиск изображения '{template_path}' на экране с порогом {threshold}")
        screenshot = _cached_screenshot()
        screenshot_cv = cv2.cvtColor(np.array(screenshot), cv2.COLOR_RGB2BGR)
        template = cv2.imread(template_path)
        if template is None:
            logger.error(f"Не удалось загрузить шаблон: {template_path}")
            return None
        template_rgb = cv2.cvtColor(template, cv2.COLOR_BGR2RGB)

        result = cv2.matchTemplate(screenshot_cv, template_rgb, cv2.TM_CCOEFF_NORMED)
        _, max_val, _, max_loc = cv2.minMaxLoc(result)
        logger.debug(f"Максимальное совпадение: {max_val}")

        if max_val >= threshold:
            th, tw = template.shape[:2]
            cx = max_loc[0] + tw // 2
            cy = max_loc[1] + th // 2
            logger.info(f"Изображение найдено на ({cx}, {cy}) с уверенностью {max_val}")
            return cx, cy

        logger.warning(f"Изображение не найдено (уверенность {max_val} ниже порога {threshold})")
        return None
    except Exception as e:
        logger.error(f"Ошибка поиска изображения: {e}")
        return None


async def find_text_on_screen(
    text: str, region: Optional[Tuple[int, int, int, int]] = None
) -> Optional[Tuple[int, int]]:
    """Locate *text* on screen via Tesseract OCR.  Results are cached in state.text_cache."""
    cache_key = (text, region)
    if cache_key in state.text_cache:
        return state.text_cache[cache_key]

    try:
        img = _cached_screenshot()
        img = img.convert("L")  # grayscale
        img = ImageEnhance.Contrast(img).enhance(2.5)
        img = ImageEnhance.Sharpness(img).enhance(2.0)
        if region:
            img = img.crop(region)

        data = pytesseract.image_to_data(
            img, output_type=pytesseract.Output.DICT, lang="eng+rus"
        )
        for i, word in enumerate(data["text"]):
            if word.lower() == text.lower() and float(data["conf"][i]) > 50:
                x = data["left"][i] + data["width"][i] // 2 + (region[0] if region else 0)
                y = data["top"][i] + data["height"][i] // 2 + (region[1] if region else 0)
                state.text_cache[cache_key] = (x, y)
                logger.info(f"Найден текст '{text}' на ({x}, {y})")
                return x, y

        state.text_cache[cache_key] = None
        logger.warning(f"Текст '{text}' не найден")
        return None
    except Exception as e:
        logger.error(f"Ошибка OCR: {e}")
        return None


# ═══════════════════════════════════════════════════════════════════════════
#  GAME ACTIONS
# ═══════════════════════════════════════════════════════════════════════════

async def click_coords(coords: Dict[str, int], action: str) -> bool:
    """Click at screen coordinates; returns True on success."""
    try:
        x, y = coords.get("X"), coords.get("Y")
        if not x or not y or x == 0 or y == 0:
            logger.error(f"Некорректные координаты для {action}: {coords}")
            return False
        if not ensure_game_active():
            logger.error(f"Не удалось кликнуть для {action}: окно игры неактивно")
            return False
        pyautogui.click(x, y)
        logger.info(f"Выполнено: {action} на координатах ({x}, {y})")
        await asyncio.sleep(1)
        return True
    except Exception as e:
        logger.error(f"Ошибка клика для {action}: {e}")
        return False


def _get_coord(
    coords: Dict[str, int],
) -> Tuple[Optional[int], Optional[int]]:
    """Extract (x, y) from a coord dict handling both 'X' and 'x' keys."""
    x = coords.get("x") or coords.get("X")
    y = coords.get("y") or coords.get("Y")
    return x, y


async def __inner_roulette_click(
    section: str, label: str, bot_msg: str, allowed_chat_id: int
) -> bool:
    """Click one coordinate set, send error message on failure."""
    coords = state.coords_data["roulette"][section]
    x, y = _get_coord(coords)
    if not x or not y:
        await state.bot.send_message(allowed_chat_id, bot_msg)
        return False
    pyautogui.moveTo(x, y, duration=0.8)
    pyautogui.leftClick()
    logger.info(f"{label} нажата")
    return True


async def roulette(message, auto: bool = False) -> None:
    """
    Spin the in-game roulette, optionally in auto-repeat mode.
    Logs action on completion.
    """
    allowed_chat_id = cfg.get_config().get("allowed_chat_id")
    if not allowed_chat_id:
        logger.error("allowed_chat_id не установлен")
        return

    chat_id = message.chat.id if hasattr(message, "chat") else message["chat"]["id"]

    # ── Validate coordinates ────────────────────────────────────────────
    required = ["casino_coords", "roulette_coords", "roulettebtn_coords"]
    for key in required:
        if key not in state.coords_data.get("roulette", {}):
            msg = f"Отсутствует ключ координат: {key}"
            logger.error(msg)
            await state.bot.send_message(allowed_chat_id, msg)
            return
        c = state.coords_data["roulette"][key]
        if not isinstance(c, dict) or c.get("X", 0) == 0 or c.get("Y", 0) == 0:
            msg = f"Нулевые или неверные координаты для {key}"
            logger.error(msg)
            await state.bot.send_message(allowed_chat_id, msg)
            return

    success = False  # BUG FIX: initialize before try/while
    try:
        logger.info(f"Запуск рулетки (auto={auto})")
        while True:
            if auto and not state.autoroulette_enabled:
                logger.info("Авто-рулетка отключена")
                await state.bot.send_message(allowed_chat_id, "Авто-рулетка остановлена")
                success = True
                break
            if not ensure_game_active():
                await state.bot.send_message(allowed_chat_id, "Ошибка: окно игры неактивно")
                break

            keyboard.send("up")
            await asyncio.sleep(1)

            if not await __inner_roulette_click(
                "casino_coords", "Казино", "Ошибка: неверные координаты приложения", allowed_chat_id
            ):
                break
            if not await __inner_roulette_click(
                "roulette_coords", "Рулетка", "Ошибка: неверные координаты кнопки рулетки", allowed_chat_id
            ):
                break
            if not await __inner_roulette_click(
                "roulettebtn_coords",
                "Кнопка прокрута",
                "Ошибка: неверные координаты кнопки прокрута",
                allowed_chat_id,
            ):
                break

            await asyncio.sleep(30)
            await state.bot.send_message(allowed_chat_id, "Рулетка прокручена")
            await take_screenshot({"chat": {"id": allowed_chat_id}})
            keyboard.send("esc")
            keyboard.send("esc")
            keyboard.send("backspace")
            logger.info("Рулетка завершена")
            success = True
            if not auto:
                break
            await asyncio.sleep(15000)  # 15 min between auto-spins
    except Exception as e:
        logger.error(f"Ошибка в roulette: {e}")
        await state.bot.send_message(allowed_chat_id, f"Ошибка рулетки: {e}")
    finally:
        await log_action(
            chat_id, "roulette", success,
            {"auto": auto} if success else {"error": "Unexpected termination or failure"},
        )


async def lottery(message, auto: bool = False) -> None:
    """Buy a lottery ticket, optionally in auto-repeat mode."""
    allowed_chat_id = cfg.get_config().get("allowed_chat_id")
    if not allowed_chat_id:
        logger.error("allowed_chat_id не установлен")
        return

    chat_id = message.chat.id if hasattr(message, "chat") else message["chat"]["id"]
    success = False

    try:
        logger.info(f"Запуск лотереи (auto={auto})")
        while True:
            if auto and not state.autolottery_enabled:
                logger.info("Авто-лотерея отключена")
                await state.bot.send_message(allowed_chat_id, "Авто-лотерея остановлена")
                success = True
                break
            if not ensure_game_active():
                await state.bot.send_message(allowed_chat_id, "Ошибка: окно игры неактивно")
                break

            keyboard.send("up")
            await asyncio.sleep(1)

            if not await click_coords(
                state.coords_data["lottery"]["lottery_coords"], "Открыто приложение лотереи"
            ):
                await state.bot.send_message(
                    allowed_chat_id, "Ошибка: неверные координаты приложения лотереи"
                )
                break
            if not await click_coords(
                state.coords_data["lottery"]["lotterybtn_coords"], "Куплен билет"
            ):
                await state.bot.send_message(
                    allowed_chat_id, "Ошибка: неверные координаты кнопки покупки"
                )
                break

            keyboard.send("backspace")
            keyboard.send("backspace")
            logger.info("Лотерея завершена")
            await state.bot.send_message(allowed_chat_id, "Билет куплен")
            success = True
            if not auto:
                break
            await asyncio.sleep(7500)  # ~2 h between auto-buys
    except Exception as e:
        logger.error(f"Ошибка в lottery: {e}")
        await state.bot.send_message(allowed_chat_id, f"Ошибка лотереи: {e}")
    finally:
        await log_action(
            chat_id, "lottery", success,
            {"auto": auto} if success else {"error": "Unexpected termination or failure"},
        )


async def antiafk(message) -> None:
    """Walk small keys periodically to avoid being AFK-kicked."""
    allowed_chat_id = cfg.get_config().get("allowed_chat_id")
    if not allowed_chat_id:
        logger.error("allowed_chat_id не установлен")
        return

    chat_id = message.chat.id if hasattr(message, "chat") else message["chat"]["id"]
    success = False

    try:
        logger.info("Запуск анти-афк")
        while state.antiafk_enabled:
            if not is_game_active():
                await state.bot.send_message(
                    allowed_chat_id, "Ошибка анти-афк: Окно игры неактивно"
                )
                logger.warning("Анти-афк: окно игры неактивно")
                break
            logger.debug("Выполнение анти-афк")
            for key in ["w", "a", "s"]:
                keyboard.press(key)
                await asyncio.sleep(0.2)
                keyboard.release(key)
                await asyncio.sleep(0.2)
            await asyncio.sleep(150)  # 2.5 min between cycles
        logger.info("Анти-афк остановлен")
        await state.bot.send_message(allowed_chat_id, "Анти-афк остановлен")
        success = True
    except Exception as e:
        logger.error(f"Ошибка в antiafk: {e}")
        await state.bot.send_message(allowed_chat_id, f"Ошибка анти-афк: {e}")
    finally:
        await log_action(
            chat_id, "antiafk", success,
            {"error": "Unexpected termination" if not success else None},
        )


async def open_game(message) -> None:
    """Launch RAGE MP and auto-connect to the configured server."""
    allowed_chat_id = cfg.get_config().get("allowed_chat_id")
    if not allowed_chat_id:
        logger.error("allowed_chat_id не установлен")
        return

    chat_id = message.chat.id if hasattr(message, "chat") else message["chat"]["id"]
    success = False

    try:
        logger.info("Запуск игры")
        CONFIG = cfg.get_config()
        rage_mp_path = CONFIG.get("rage_mp_path")
        if not rage_mp_path or not os.path.exists(rage_mp_path):
            logger.error("Путь к RAGE MP невалиден или файл не существует")
            await state.bot.send_message(allowed_chat_id, "Ошибка: RAGE MP не найден")
            return

        connection_type = CONFIG.get("connection_type", 1)
        server_list = [
            f"{state.server}.gta5rp.com",
            f"v2-{state.server}.gta5rp.com",
            f"v3-{state.server}.gta5rp.com",
        ]
        if connection_type < 1 or connection_type > len(server_list):
            logger.error(f"Недопустимый connection_type: {connection_type}")
            await state.bot.send_message(
                allowed_chat_id, f"Ошибка: недопустимый тип подключения {connection_type}"
            )
            return

        server_address = server_list[connection_type - 1]
        logger.info(f"Используется адрес сервера: {server_address} (connection_type: {connection_type})")

        subprocess.Popen(("start", rage_mp_path), shell=True)
        await asyncio.sleep(10)

        for attempt in range(5):
            logger.info(f"Попытка {attempt + 1}/5 найти поле ввода сервера")
            try:
                search = pyautogui.locateCenterOnScreen("img/connect.png", confidence=0.7)
                if search:
                    x, y = search
                    pyautogui.click(x, y)
                    await asyncio.sleep(1)

                    # BUG FIX: try connect_ru.png first, then connect_eng.png
                    position = None
                    try:
                        position = pyautogui.locateCenterOnScreen(
                            "img/connect_ru.png", confidence=0.7
                        )
                    except pyautogui.ImageNotFoundException:
                        pass
                    if not position:
                        try:
                            position = pyautogui.locateCenterOnScreen(
                                "img/connect_eng.png", confidence=0.7
                            )
                        except pyautogui.ImageNotFoundException:
                            pass

                    if position:
                        px, py_pos = position
                        await asyncio.sleep(1)
                        pyautogui.click(px - 40, py_pos + 40)
                        keyboard.press_and_release("ctrl+a")
                        keyboard.write(server_address)
                        pyautogui.click(px + 200, py_pos + 40)
                        logger.info(f"Введен адрес сервера: {server_address}")
                    else:
                        logger.warning("connect_ru/connect_eng не найдены, пропускаю ввод адреса")

                    await asyncio.sleep(10)
                    try:
                        ok = pyautogui.locateCenterOnScreen("img/okbutton.png", confidence=0.7)
                    except pyautogui.ImageNotFoundException:
                        await asyncio.sleep(1)
                        continue

                    if ok:
                        pyautogui.click(ok)
                        logger.info("Сервер подтвержден")
                    else:
                        logger.info("Кнопка OK не найдена, продолжаем выполнение")

                    await asyncio.sleep(90)
                    await enter_server({"chat": {"id": allowed_chat_id}})
                    success = True
                    break

                logger.info("Поле поиска не найдено")
            except pyautogui.ImageNotFoundException:
                logger.warning(f"Попытка {attempt + 1}/5: изображение не найдено")
                await asyncio.sleep(5)
            except Exception as e:
                logger.warning(f"Попытка {attempt + 1}/5 не удалась: {e}")
                await asyncio.sleep(5)

        if not success:
            await state.bot.send_message(allowed_chat_id, "Не удалось найти поле поиска")
            logger.error("Превышено количество попыток")
    except Exception as e:
        await state.bot.send_message(allowed_chat_id, f"Ошибка запуска игры: {e}")
        logger.error(f"open_game: {e}")
    finally:
        await log_action(
            chat_id, "open_game", success,
            {"error": "Failed to start game" if not success else None},
        )


async def wait_for_loading_screen() -> bool:
    """Wait up to 60 s for the loading screen to finish.  Auto-switch connection type on timeout."""
    allowed_chat_id = cfg.get_config().get("allowed_chat_id")
    if not allowed_chat_id:
        logger.error("allowed_chat_id не установлен")
        return False  # BUG FIX: return early, don't try to send_message on None

    max_wait = 60
    interval = 5
    elapsed = 0

    while elapsed < max_wait:
        try:
            found = any(
                [
                    await find_text_on_screen("Establishing"),
                    await find_text_on_screen("Loading"),
                    await find_text_on_screen("Finishing"),
                ]
            )
            if found:
                logger.info(f"Экран загрузки активен (прошло {elapsed} сек), ждём {interval} секунд")
                await asyncio.sleep(interval)
                elapsed += interval
            else:
                logger.info("Экран загрузки завершён")
                return True
        except Exception as e:
            logger.error(f"Ошибка при проверке экрана загрузки: {e}")
            await state.bot.send_message(allowed_chat_id, f"Ошибка при проверке экрана загрузки: {e}")
            return False

    logger.warning(f"Превышено время ожидания ({max_wait} секунд)")
    CONFIG = cfg.get_config()
    connection_type = CONFIG.get("connection_type", 1)
    server_list = [
        f"{state.server}.gta5rp.com",
        f"v2-{state.server}.gta5rp.com",
        f"v3-{state.server}.gta5rp.com",
    ]

    try:
        if connection_type < len(server_list):
            new_ct = connection_type + 1
            CONFIG["connection_type"] = new_ct
            cfg.save_config(CONFIG)
            logger.info(f"Тип подключения изменён на {new_ct} (адрес: {server_list[new_ct - 1]})")
            await state.bot.send_message(
                allowed_chat_id,
                f"Не получилось подключиться к серверу. "
                f"Тип подключения изменён на {new_ct} ({server_list[new_ct - 1]})",
            )
            await rec_to_serv({"chat": {"id": allowed_chat_id}})
            return False
        else:
            logger.error(f"Достигнуто максимальное значение connection_type: {connection_type}")
            await state.bot.send_message(
                allowed_chat_id,
                f"Не удалось подключиться: достигнуто максимальное значение типа подключения ({connection_type})",
            )
            return False
    except Exception as e:
        logger.error(f"Ошибка при обновлении connection_type: {e}")
        await state.bot.send_message(allowed_chat_id, f"Ошибка при смене типа подключения: {e}")
        return False


async def enter_server(message) -> None:
    """Enter the GTA 5 RP server: enter password, select character, choose last location."""
    state.entered = True
    allowed_chat_id = cfg.get_config().get("allowed_chat_id")
    if not allowed_chat_id:
        logger.error("allowed_chat_id не установлен")
        return

    chat_id = message.chat.id if hasattr(message, "chat") else message["chat"]["id"]
    success = False

    try:
        logger.info("Попытка входа на сервер")
        for attempt in range(5):
            if not state.entered:
                break
            logger.info(f"Попытка {attempt + 1}/5 входа на сервер")
            if not ensure_game_active():
                await state.bot.send_message(allowed_chat_id, "Ошибка: окно игры неактивно")
                break

            # ── Find password field ─────────────────────────────────────
            pass_loc = None
            for pa in range(3):
                try:
                    pass_loc = pyautogui.locateCenterOnScreen(
                        "img/pass.png", confidence=0.7, grayscale=True
                    )
                    if pass_loc:
                        break
                    logger.info(f"Попытка {pa + 1}/3: 'pass.png' не найдено, ждём 5 сек")
                    await asyncio.sleep(5)
                except pyautogui.ImageNotFoundException:
                    await asyncio.sleep(5)
                except Exception as e:
                    logger.error(f"Ошибка при поиске 'pass.png': {e}")
                    await asyncio.sleep(5)

            if not pass_loc:
                logger.info("Изображение 'Пароль' не найдено")
                await asyncio.sleep(10)
                continue

            x, y = pass_loc
            pyautogui.click(x + 40, y)
            await asyncio.sleep(0.5)
            keyboard.write(state.password)
            await asyncio.sleep(0.5)
            pyautogui.click(x + 30, y + 50)
            logger.info("Пароль введен")
            await asyncio.sleep(2)

            # ── Select character ────────────────────────────────────────
            try:
                personaj = pyautogui.locateCenterOnScreen(
                    "img/personaj.png", confidence=0.7
                )
                if personaj:
                    pyautogui.click(personaj)
                    logger.info("Персонаж выбран")
            except pyautogui.ImageNotFoundException:
                pass
            except Exception as e:
                logger.error(f"Ошибка при поиске 'personaj.png': {e}")

            await asyncio.sleep(1)

            # ── Press Enter ─────────────────────────────────────────────
            try:
                enter_loc = pyautogui.locateCenterOnScreen(
                    "img/enter.png", confidence=0.7
                )
            except pyautogui.ImageNotFoundException:
                enter_loc = None
            except Exception as e:
                logger.error(f"Ошибка при поиске 'enter.png': {e}")
                enter_loc = None

            if enter_loc:
                pyautogui.click(enter_loc)
                logger.info("Нажата кнопка входа")
                await asyncio.sleep(8)
            else:
                await state.bot.send_message(allowed_chat_id, "Не удалось найти кнопку входа")
                await asyncio.sleep(5)
                continue

            # ── Last location ───────────────────────────────────────────
            try:
                last_loc = pyautogui.locateCenterOnScreen(
                    "img/last.png", confidence=0.7, grayscale=True
                )
            except pyautogui.ImageNotFoundException:
                last_loc = None
            except Exception as e:
                logger.error(f"Ошибка при поиске 'last.png': {e}")
                last_loc = None

            if last_loc:
                pyautogui.click(last_loc)
                logger.info("Выбрана последняя локация")
                await asyncio.sleep(10)
                try:
                    enter_last = pyautogui.locateCenterOnScreen(
                        "img/enter_last.png", confidence=0.7
                    )
                except pyautogui.ImageNotFoundException:
                    enter_last = None
                except Exception as e:
                    logger.error(f"Ошибка при поиске 'enter_last.png': {e}")
                    enter_last = None

                if enter_last:
                    pyautogui.click(enter_last)
                    logger.info("Успешный вход")
                else:
                    logger.info("Не удалось подтвердить локацию, продолжаю работу")
            else:
                logger.info("Не удалось найти последнюю локацию, продолжаю работу")

            state.entered = False
            logger.info("Успешный вход")
            await state.bot.send_message(allowed_chat_id, "Зашел в игру")
            await take_screenshot({"chat": {"id": allowed_chat_id}})
            success = True
            break

        if not success:
            await state.bot.send_message(allowed_chat_id, "Не удалось войти в игру")
            logger.error("Превышено количество попыток")
    except Exception as e:
        logger.error(f"Критическая ошибка в enter_server: {e}")
        await state.bot.send_message(allowed_chat_id, f"Ошибка входа: {e}")
    finally:
        await log_action(
            chat_id, "enter_server", success,
            {"error": "Failed to enter server" if not success else None},
        )


async def rec_to_serv(message) -> None:
    """Reconnect to the GTA 5 RP server (F1 -> search -> wait -> enter)."""
    allowed_chat_id = cfg.get_config().get("allowed_chat_id")
    if not allowed_chat_id:
        logger.error("allowed_chat_id не установлен")
        return

    chat_id = message.chat.id if hasattr(message, "chat") else message["chat"]["id"]
    success = False

    try:
        logger.info("Запуск переподключения")
        for attempt in range(3):
            if not ensure_game_active():
                await state.bot.send_message(allowed_chat_id, "Ошибка: окно игры неактивно")
                break

            logger.info(f"Попытка {attempt + 1}/3 переподключения")
            keyboard.press("f1")
            await asyncio.sleep(0.1)
            keyboard.release("f1")
            logger.info("Открыто меню (F1)")
            await asyncio.sleep(2)

            search = await find_text_on_screen("search")
            if search:
                sx, sy = search
                pyautogui.click(sx, sy)
                await asyncio.sleep(1)
                keyboard.write(state.server)
                await asyncio.sleep(1)
                pyautogui.click(sx, sy + 40)
                logger.info("Введен сервер")

                if await wait_for_loading_screen():
                    await asyncio.sleep(10)
                    await enter_server({"chat": {"id": allowed_chat_id}})
                    success = True
                    break
                # wait_for_loading_screen returned False — try next attempt
            else:
                logger.warning(f"Попытка {attempt + 1}/3 не удалась (search text not found)")
            await asyncio.sleep(5)

        if not success:
            await state.bot.send_message(allowed_chat_id, "Не удалось переподключиться")
            logger.error("Превышено количество попыток")
    except Exception as e:
        logger.error(f"rec_to_serv: {e}")
        await state.bot.send_message(allowed_chat_id, f"Ошибка переподключения: {e}")
    finally:
        await log_action(
            chat_id, "rec_to_serv", success,
            {"error": "Failed to reconnect" if not success else None},
        )


async def take_screenshot(message) -> None:
    """Take a screenshot and send it via Telegram."""
    allowed_chat_id = cfg.get_config().get("allowed_chat_id")
    if not allowed_chat_id:
        logger.error("allowed_chat_id не установлен")
        return

    try:
        logger.debug(f"Создание скриншота для чата {allowed_chat_id}")
        screenshot = pyautogui.screenshot()
        screenshot.save("screenshot.png")
        with open("screenshot.png", "rb") as photo:
            await state.bot.send_photo(allowed_chat_id, photo)
        os.remove("screenshot.png")
        logger.info("Скриншот отправлен")
    except Exception as e:
        logger.error(f"Ошибка скриншота: {e}")
        await state.bot.send_message(allowed_chat_id, f"Ошибка скриншота: {e}")


# ═══════════════════════════════════════════════════════════════════════════
#  UPDATER
# ═══════════════════════════════════════════════════════════════════════════

def restart_script() -> None:
    """Restart the current process (frozen .exe or .py)."""
    try:
        logger.info("Перезагрузка скрипта")
        if getattr(sys, "frozen", False):
            executable = sys.executable
            subprocess.Popen([executable, "--restarted"])
        else:
            entry_point = Path(sys.argv[0]).resolve()
            subprocess.Popen([sys.executable, str(entry_point), "--restarted"])
        logger.debug("Новый процесс запущен")
        sys.exit(0)
    except Exception as e:
        logger.error(f"Ошибка при перезагрузке скрипта: {e}")
        raise


def check_version() -> Tuple[Optional[str], Optional[str]]:
    """Fetch remote version and status from Pastebin."""
    try:
        response = requests.get(cfg.VERSION_URL, timeout=5)
        response.raise_for_status()
        lines = response.text.strip().splitlines()
        remote_version = lines[0].strip()
        status = next(
            (line.split(": ")[1] for line in lines if line.startswith("status: ")),
            "unknown",
        )
        logger.info(f"Проверена версия: {remote_version}, статус: {status}")
        return remote_version, status
    except Exception as e:
        logger.error(f"Ошибка проверки версии: {e}")
        return None, None


def download_file(url: str, dest_path: Path) -> bool:
    """Download *url* to *dest_path*.  Returns True on success."""
    try:
        response = requests.get(url, stream=True, timeout=10)
        response.raise_for_status()
        with open(dest_path, "wb") as f:
            total = 0
            for chunk in response.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)
                    total += len(chunk)
        logger.debug(f"File downloaded: {dest_path}, size: {total} bytes")
        if total < 1024:
            logger.error(f"Downloaded file {dest_path} is too small ({total} bytes)")
            return False
        return True
    except requests.exceptions.RequestException as e:
        logger.error(f"Error downloading file from {url}: {e}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error during download: {e}")
        return False


def replace_and_restart(new_file_path: Path, new_version: Optional[str] = None) -> None:
    """Replace current executable with *new_file_path* and restart."""
    try:
        # Use sys.argv[0] (main.py) for .py mode; sys.executable for frozen mode
        current_file = (
            Path(sys.executable)
            if getattr(sys, "frozen", False)
            else Path(sys.argv[0]).resolve()
        )
        old_file = current_file.with_suffix(".old")

        if old_file.exists():
            old_file.unlink()
        shutil.move(current_file, old_file)
        shutil.move(new_file_path, current_file)

        if new_file_path.exists():
            new_file_path.unlink()

        if new_version:
            CONFIG = cfg.get_config()
            CONFIG["version"] = new_version
            cfg.save_config(CONFIG)

        if getattr(sys, "frozen", False):
            subprocess.Popen([str(current_file)])
        else:
            subprocess.Popen([sys.executable, str(current_file)])

        logger.debug("Программа перезапускается")
        sys.exit(0)
    except Exception as e:
        logger.error(f"Ошибка при замене или перезапуске: {e}")
        raise


# ═══════════════════════════════════════════════════════════════════════════
#  IMAGE ASSETS
# ═══════════════════════════════════════════════════════════════════════════

def _load_image_urls() -> Dict[str, str]:
    """Build image URL dict from .env variables (IMAGE_*)."""
    mapping = {
        "connect.png":       "IMAGE_CONNECT",
        "connect_ru.png":    "IMAGE_CONNECT_RU",
        "connect_eng.png":   "IMAGE_CONNECT_ENG",
        "okbutton.png":      "IMAGE_OKBUTTON",
        "pass.png":          "IMAGE_PASS",
        "personaj.png":      "IMAGE_PERSONAJ",
        "enter.png":         "IMAGE_ENTER",
        "last.png":          "IMAGE_LAST",
        "enter_last.png":    "IMAGE_ENTER_LAST",
    }
    urls = {}
    missing = []
    for filename, env_key in mapping.items():
        url = os.getenv(env_key)
        if url:
            urls[filename] = url
        else:
            missing.append(env_key)
    if missing:
        logger.warning(f"Missing IMAGE_* env vars: {', '.join(missing)}")
    return urls


def check_and_download_images() -> bool:
    """Ensure every known image exists locally; download missing ones from .env URLs."""
    logger.info("Проверка наличия .png файлов в папке img")
    img_dir = Path("img")
    img_dir.mkdir(exist_ok=True)

    image_urls = _load_image_urls()
    if not image_urls:
        logger.warning("Нет IMAGE_* переменных в .env — загрузка изображений невозможна")
        return False

    all_ok = True
    for name, url in image_urls.items():
        path = img_dir / name
        if path.exists():
            logger.debug(f"Файл {name} уже существует")
            continue
        logger.warning(f"Файл {name} не найден, загрузка…")
        if download_file(url, path):
            logger.info(f"Файл {name} успешно загружен")
        else:
            logger.error(f"Не удалось загрузить {name}")
            all_ok = False

    if all_ok:
        logger.info("Все необходимые .png файлы присутствуют")
    else:
        logger.error("Некоторые .png файлы отсутствуют или не удалось их загрузить")
    return all_ok
