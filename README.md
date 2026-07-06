
<div align="center">
  <br>
  <h1>🧿 Blessware</h1>
  <p align="center">
    <strong>Telegram-remote automation for GTA 5 Role Play (RAGE MP)</strong>
  </p>
  <p align="center">
    <img src="https://img.shields.io/badge/version-3.0.2-00C4B4?style=flat-square" alt="Version">
    <img src="https://img.shields.io/badge/python-3.11-3776AB?style=flat-square&logo=python" alt="Python">
    <img src="https://img.shields.io/badge/license-proprietary-FF5555?style=flat-square" alt="License">
    <img src="https://img.shields.io/badge/status-stable-00C4B4?style=flat-square" alt="Status">
    <img src="https://img.shields.io/badge/platform-windows-0078D6?style=flat-square&logo=windows" alt="Platform">
  </p>
  <br>
</div>

---

**Blessware** — это автоматизация для GTA 5 RP, управляемая через Telegram-бота.  
Скрипт запускает игру, подключается к серверу, вводит пароль, выбирает персонажа и выполняет рутинные действия: крутит рулетку, покупает лотерейные билеты, следит чтобы вас не кикнуло за бездействие — и всё это по команде из телефона.

---

## ✨ Возможности

| Категория | Фича | Описание |
|---|---|---|
| 🎰 | **Авто-рулетка** | Прокрутка казино-рулетки в одно нажатие или по расписанию |
| 🎫 | **Авто-лотерея** | Автоматическая покупка лотерейных билетов |
| 💤 | **Анти-АФК** | Имитация активности (ходьба WASD), чтобы не выкинуло за бездействие |
| 🔁 | **Авто-переподключение** | При кике или в 07:03 по МСК — автоматический вход на сервер |
| 🚀 | **Управление игрой** | Запуск / перезапуск RAGE MP, ввод пароля, выбор персонажа |
| 📸 | **Скриншоты** | Моментальный скриншот экрана через Telegram |
| 📊 | **Статистика** | Графики использования (день/неделя/месяц) |
| 🔐 | **Лицензирование** | HWID-привязка ключей через Supabase |
| 📋 | **Запись координат** | Интерактивная настройка позиций кликов через Telegram |

---

## 📸 Как это выглядит

```
Telegram Bot                          GTA 5 RP
┌─────────────────┐                  ┌─────────────────┐
│                 │   /roulette      │                 │
│   🧿 Blessware  │ ──────────────►  │   🎰 Казино     │
│                 │                  │                 │
│   ✅ Прокручено  │ ◄────────────── │   💰 +5000$    │
│                 │   screenshot     │                 │
└─────────────────┘                  └─────────────────┘
        │                                    │
        └──────────── OCR (Tesseract) ────────┘
                     + OpenCV
```

Скрипт использует **компьютерное зрение** (OpenCV + Tesseract OCR): находит кнопки на экране, кликает в нужные координаты, отслеживает состояние загрузки и сообщает о результате в Telegram.

---

## 🚀 Быстрый старт

### Требования

- Windows 10 / 11
- Python 3.11
- [Tesseract OCR 5.5+](https://github.com/tesseract-ocr/tesseract/releases)
- RAGE MP + GTA 5
- Telegram-бот (через [@BotFather](https://t.me/BotFather))
- Аккаунт Supabase (для лицензирования)

### Установка

```bash
# Клонировать репозиторий
git clone https://github.com/rapixcode/blessware.git
cd blessware

# Установить зависимости
pip install -r requirements.txt

# Настроить окружение
cp .env.example .env
# Отредактировать .env — вставить свои токены и URL
```

### Запуск

```bash
python main.py
```

При первом запуске скрипт запросит:
- **Ключ активации** — лицензионный ключ из Supabase
- **Токен бота** — токен Telegram-бота от BotFather
- **Пароль** — пароль от вашего GTA 5 RP аккаунта
- **Сервер** — адрес игрового сервера

Все введённые данные сохраняются локально (`source/`) — повторный ввод не потребуется.

---

## 🤖 Команды бота

### Игровые

| Кнопка | Действие |
|---|---|
| `Запустить игру` | Открывает RAGE MP, подключается к серверу |
| `Перезапустить игру` | Закрывает GTA 5 и открывает заново |
| `Переподключиться к серверу` | Перезаходит на сервер через F1 |
| `Прокрутить рулетку` | Одиночный прокрут рулетки |
| `Купить лотерейный билет` | Покупка одного билета |

### Автоматизация

| Кнопка | Действие |
|---|---|
| `Включить / Выключить анти-афк` | Фоновое нажатие клавиш каждые 2.5 мин |
| `Включить / Выключить авто-рулетку` | Циклический прокрут каждые 15 мин |
| `Включить / Выключить авто-лотерею` | Циклическая покупка каждые 2 ч |
| `Настройки анти-афк / авто-рулетки / авто-лотереи` | Управление режимами |

### Сервисные

| Кнопка | Действие |
|---|---|
| `Сделать скриншот экрана` | Отправляет скриншот в чат |
| `Показать статистику` | График использования (день/неделя/месяц) |
| `Перезагрузить скрипт` | Полный рестарт процесса |
| `Выключить ПК` / `Перезагрузить ПК` | Управление питанием |

---

## 🧠 Архитектура

```
┌──────────────────────────────────────────────────────────┐
│                     main.py                               │
│  ┌──────────────┐  ┌──────────────┐  ┌────────────────┐ │
│  │  auth / keys  │  │  bot setup   │  │  background    │ │
│  │  (Supabase)   │  │  (Telegram)  │  │  tasks         │ │
│  └──────┬───────┘  └──────┬───────┘  └───────┬────────┘ │
│         │                 │                   │          │
└─────────┼─────────────────┼───────────────────┼──────────┘
          │                 │                   │
     ┌────▼────┐      ┌────▼────┐        ┌─────▼─────┐
     │ db.py   │      │ bot.py  │        │automation │
     │ Supabase│      │ handlers│        │ .py       │
     │ queries │      │ states  │        │ OCR,      │
     └─────────┘      └─────────┘        │ img match,│
                                          │ clicks    │
     ┌──────────────┐  ┌──────────────┐   └───────────┘
     │ config.py    │  │ state.py     │
     │ .env + json  │  │ shared state │
     └──────────────┘  └──────────────┘
```

### Ключевые модули

| Модуль | Назначение |
|---|---|
| `main.py` | Точка входа: авторизация, загрузка, запуск polling |
| `bot.py` | Обработчики команд Telegram-бота, конечные автоматы |
| `automation.py` | Взаимодействие с игрой: OCR, скриншоты, клики, обновления |
| `config.py` | Загрузка `.env` и `config.json`, управление настройками |
| `db.py` | Supabase: проверка ключей, HWID, статистика, активные юзеры |
| `state.py` | Разделяемое состояние между модулями (синглтон) |
| `logger_setup.py` | Логирование с ротацией (10 MB, backupCount=3) |

---

## 🛠 Технологии

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.11-3776AB?style=for-the-badge&logo=python" alt="Python">
  <img src="https://img.shields.io/badge/PyTelegramBotAPI-4.20+-00C4B4?style=for-the-badge&logo=telegram" alt="Telegram">
  <img src="https://img.shields.io/badge/Supabase-2.0+-3ECF8E?style=for-the-badge&logo=supabase" alt="Supabase">
  <img src="https://img.shields.io/badge/OpenCV-4.8+-5C3EE8?style=for-the-badge&logo=opencv" alt="OpenCV">
  <img src="https://img.shields.io/badge/Tesseract-OCR-00BFFF?style=for-the-badge" alt="Tesseract">
  <img src="https://img.shields.io/badge/PyAutoGUI-0.9+-FF6F00?style=for-the-badge" alt="PyAutoGUI">
  <img src="https://img.shields.io/badge/Matplotlib-3.7+-11557C?style=for-the-badge&logo=python" alt="Matplotlib">
</p>

- **🤖 Telegram API** — PyTelegramBotAPI (async) для команд и callback'ов
- **🗄️ Supabase** — хранение лицензионных ключей, статистики, активных сессий
- **👁️ OpenCV** — поиск изображений на экране (template matching)
- **📝 Tesseract OCR** — распознавание текста (кнопки, статусы загрузки)
- **🖱️ PyAutoGUI** — управление мышью и клавиатурой
- **📊 Matplotlib** — генерация графиков статистики
- **🔐 HWID привязка** — PowerShell command через WMI

---

## 📁 Структура проекта

```
blessware/
├── main.py                # Точка входа
├── bot.py                 # Telegram-обработчики
├── automation.py          # Игровая автоматизация
├── config.py              # Конфигурация + .env
├── db.py                  # Supabase-запросы
├── state.py               # Разделяемое состояние
├── logger_setup.py        # Логирование
├── admin_panel.py         # Админ-панель
├── blessware_launcher.py  # GUI-лаунчер (PyQt6)
├── requirements.txt       # Зависимости
├── .env.example           # Пример конфигурации
├── .gitignore
├── img/                   # OCR-шаблоны (.png)
│   └── .gitkeep
└── source/                # Локальные данные (gitignored)
    ├── token.json
    ├── pass.json
    ├── server.json
    └── coords.json
```

---

## 🤝 Как внести вклад

Проект приватный и работает по подписке, но если вы нашли баг или хотите предложить идею:

1. Откройте **Issue** на GitHub
2. Напишите в поддержку Telegram: [@blesswaresup](https://t.me/blesswaresup)
3. Подпишитесь на канал обновлений: [@blesspub](https://t.me/blesspub)

---

## 📜 Лицензия

Proprietary. Использование только с действующим лицензионным ключом.

---

<div align="center">
  <sub>
    Сделано с 🧿 для GTA 5 RP<br>
    <a href="https://t.me/blesspub">📢 Канал</a> ·
    <a href="https://t.me/blesswaresup">🆘 Поддержка</a> ·
    <a href="https://github.com/rapixcode/blessware">🐙 GitHub</a>
  </sub>
</div>
