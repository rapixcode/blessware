import sys
import os
import time
import webbrowser
import asyncio
from datetime import datetime
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QProgressBar, QTabWidget, QFrame, QGraphicsOpacityEffect,
    QStyle, QStyleFactory
)
from PyQt6.QtCore import Qt, QTimer, QPropertyAnimation, QEventLoop
from PyQt6.QtGui import QIcon, QPixmap, QFont, QPalette, QColor, QGuiApplication
import getpass

# Предполагается, что функции из main2.py доступны
from main import setup_bot, CONFIG, get_active_users_count, check_key

class BlesswareUI(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setGeometry(100, 100, 800, 600)
        self.center_window()
        self.current_opacity = 0.95  # Легкая прозрачность
        self.init_ui()

    def center_window(self):
        screen = QGuiApplication.primaryScreen().geometry()
        size = self.geometry()
        self.move(
            (screen.width() - size.width()) // 2,
            (screen.height() - size.height()) // 2
        )

    def init_ui(self):
        # Главный виджет с темным фоном
        self.main_widget = QWidget(self)
        self.setCentralWidget(self.main_widget)
        self.main_layout = QVBoxLayout(self.main_widget)
        self.main_layout.setContentsMargins(0, 0, 0, 0)

        # Пользовательская панель заголовка
        self.title_bar = QWidget(self)
        self.title_bar.setFixedHeight(40)
        self.title_bar.setStyleSheet("background-color: #1A2526; border-top-left-radius: 10px; border-top-right-radius: 10px;")
        title_layout = QHBoxLayout(self.title_bar)
        title_layout.setContentsMargins(10, 0, 10, 0)

        # Заголовок
        title_label = QLabel("Blessware")
        title_label.setStyleSheet("color: #FFFFFF; font-size: 16px; font-weight: bold;")
        title_layout.addWidget(title_label)

        title_layout.addStretch()

        # Кнопка Telegram
        telegram_btn = QPushButton()
        telegram_btn.setFixedSize(24, 24)
        telegram_btn.setIcon(QIcon("telegram_icon.png"))  # Убедитесь, что у вас есть этот значок
        telegram_btn.setStyleSheet("background: transparent; border: none;")
        telegram_btn.clicked.connect(self.open_telegram)
        title_layout.addWidget(telegram_btn)

        # Кнопки управления окном
        minimize_btn = QPushButton("−")
        minimize_btn.setFixedSize(24, 24)
        minimize_btn.setStyleSheet("background: #2A3637; color: #FFFFFF; border: none; border-radius: 12px;")
        minimize_btn.clicked.connect(self.showMinimized)
        title_layout.addWidget(minimize_btn)

        close_btn = QPushButton("×")
        close_btn.setFixedSize(24, 24)
        close_btn.setStyleSheet("background: #FF5555; color: #FFFFFF; border: none; border-radius: 12px;")
        close_btn.clicked.connect(self.close)
        title_layout.addWidget(close_btn)

        self.main_layout.addWidget(self.title_bar)

        # Начнем с экрана загрузки
        self.show_loading_screen()

    def show_loading_screen(self):
        self.loading_widget = QWidget()
        self.loading_widget.setStyleSheet("background-color: #1E2A2B; border-bottom-left-radius: 10px; border-bottom-right-radius: 10px;")
        loading_layout = QVBoxLayout(self.loading_widget)
        loading_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # Логотип
        logo_label = QLabel()
        logo_path = "icon.png"
        if os.path.exists(logo_path):
            pixmap = QPixmap(logo_path)
            logo_label.setPixmap(pixmap.scaled(200, 200, Qt.AspectRatioMode.KeepAspectRatio))
        else:
            logo_label.setText("Логотип не найден")
            logo_label.setStyleSheet("color: #FF5555; font-size: 16px;")
        loading_layout.addWidget(logo_label, alignment=Qt.AlignmentFlag.AlignCenter)

        # Полоса прогресса
        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedWidth(300)
        self.progress_bar.setStyleSheet("""
            QProgressBar {
                background-color: #2A3637;
                border: none;
                border-radius: 5px;
                text-align: center;
                color: #FFFFFF;
            }
            QProgressBar::chunk {
                background-color: #00C4B4;
                border-radius: 5px;
            }
        """)
        self.progress_bar.setValue(0)
        loading_layout.addWidget(self.progress_bar)

        self.main_layout.addWidget(self.loading_widget)

        # Симуляция загрузки
        self.progress = 0
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_progress)
        self.timer.start(10)  # Обновление каждые 10 мс для общей длительности 1 секунда

    def update_progress(self):
        self.progress += 1
        self.progress_bar.setValue(self.progress)
        if self.progress >= 100:
            self.timer.stop()
            self.main_layout.removeWidget(self.loading_widget)
            self.loading_widget.deleteLater()
            self.show_auth_screen()

    def show_auth_screen(self):
        self.auth_widget = QWidget()
        self.auth_widget.setStyleSheet("background-color: #1E2A2B; border-bottom-left-radius: 10px; border-bottom-right-radius: 10px;")
        auth_layout = QVBoxLayout(self.auth_widget)
        auth_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # Заголовок
        auth_title = QLabel("Введите ключ активации")
        auth_title.setStyleSheet("color: #FFFFFF; font-size: 20px; font-weight: bold;")
        auth_layout.addWidget(auth_title, alignment=Qt.AlignmentFlag.AlignCenter)

        # Поле ввода ключа
        self.key_input = QLineEdit()
        self.key_input.setFixedWidth(300)
        self.key_input.setStyleSheet("""
            QLineEdit {
                background-color: #2A3637;
                color: #FFFFFF;
                border: 1px solid #00C4B4;
                border-radius: 5px;
                padding: 5px;
            }
        """)
        self.key_input.setPlaceholderText("Ключ активации")
        auth_layout.addWidget(self.key_input, alignment=Qt.AlignmentFlag.AlignCenter)

        # Кнопка авторизации
        auth_btn = QPushButton("Авторизоваться")
        auth_btn.setFixedWidth(300)
        auth_btn.setStyleSheet("""
            QPushButton {
                background-color: #00C4B4;
                color: #FFFFFF;
                border: none;
                border-radius: 5px;
                padding: 10px;
                font-size: 14px;
            }
            QPushButton:hover {
                background-color: #00A399;
            }
        """)
        auth_btn.clicked.connect(self.authorize)
        auth_layout.addWidget(auth_btn, alignment=Qt.AlignmentFlag.AlignCenter)

        self.main_layout.addWidget(self.auth_widget)

    def authorize(self):
        key = self.key_input.text().strip()
        if not key:
            return

        # Используем QEventLoop для ожидания асинхронного вызова
        loop = QEventLoop()
        asyncio.set_event_loop(loop)
        result = loop.run_until_complete(check_key(key))
        loop.close()

        if result["status"]:
            self.main_layout.removeWidget(self.auth_widget)
            self.auth_widget.deleteLater()
            self.show_main_menu()
        else:
            error_label = QLabel(result["message"])
            error_label.setStyleSheet("color: #FF5555; font-size: 14px;")
            self.auth_widget.layout().addWidget(error_label, alignment=Qt.AlignmentFlag.AlignCenter)

    def show_main_menu(self):
        self.main_menu_widget = QWidget()
        self.main_menu_widget.setStyleSheet("background-color: #1E2A2B; border-bottom-left-radius: 10px; border-bottom-right-radius: 10px;")
        main_menu_layout = QVBoxLayout(self.main_menu_widget)

        # Вкладки
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet("""
            QTabWidget::pane {
                background-color: #1E2A2B;
                border: none;
            }
            QTabBar::tab {
                background-color: #2A3637;
                color: #FFFFFF;
                padding: 10px;
                border-top-left-radius: 5px;
                border-top-right-radius: 5px;
                margin-right: 2px;
            }
            QTabBar::tab:selected {
                background-color: #00C4B4;
            }
        """)

        # Вкладка "Главная"
        home_tab = QWidget()
        home_layout = QHBoxLayout(home_tab)

        # Боковая панель
        sidebar = QFrame()
        sidebar.setFixedWidth(200)
        sidebar.setStyleSheet("background-color: rgba(42, 54, 55, 0.8); border: none;")
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        subscription_label = QLabel(f"Подписка активна до: Не указано")
        subscription_label.setStyleSheet("color: #FFFFFF; font-size: 14px;")
        sidebar_layout.addWidget(subscription_label)

        version_label = QLabel(f"Версия: {CONFIG['version']}")
        version_label.setStyleSheet("color: #FFFFFF; font-size: 14px;")
        sidebar_layout.addWidget(version_label)

        users_online = get_active_users_count()
        online_label = QLabel(f"Пользователей в сети: {users_online}")
        online_label.setStyleSheet("color: #FFFFFF; font-size: 14px;")
        sidebar_layout.addWidget(online_label)

        home_layout.addWidget(sidebar)

        # Основной контент вкладки "Главная"
        home_content = QWidget()
        home_content_layout = QVBoxLayout(home_content)
        home_content_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        username = getpass.getuser()
        welcome_label = QLabel(f"С возвращением, {username}!")
        welcome_label.setStyleSheet("color: #FFFFFF; font-size: 24px; font-weight: bold;")
        home_content_layout.addWidget(welcome_label, alignment=Qt.AlignmentFlag.AlignCenter)

        current_date = datetime.now().strftime("%Y-%m-%d")
        date_label = QLabel(f"Сегодня: {current_date}")
        date_label.setStyleSheet("color: #FFFFFF; font-size: 16px;")
        home_content_layout.addWidget(date_label, alignment=Qt.AlignmentFlag.AlignCenter)

        current_time = datetime.now().strftime("%H:%M:%S")
        time_label = QLabel(f"Время: {current_time}")
        time_label.setStyleSheet("color: #FFFFFF; font-size: 16px;")
        home_content_layout.addWidget(time_label, alignment=Qt.AlignmentFlag.AlignCenter)

        # Кнопка "Запустить бота"
        start_bot_btn = QPushButton("Запустить бота")
        start_bot_btn.setFixedWidth(200)
        start_bot_btn.setStyleSheet("""
            QPushButton {
                background-color: #00C4B4;
                color: #FFFFFF;
                border: none;
                border-radius: 5px;
                padding: 10px;
                font-size: 14px;
            }
            QPushButton:hover {
                background-color: #00A399;
            }
        """)
        start_bot_btn.clicked.connect(self.start_bot)
        home_content_layout.addWidget(start_bot_btn, alignment=Qt.AlignmentFlag.AlignCenter)

        home_layout.addWidget(home_content)
        self.tabs.addTab(home_tab, "Главная")

        # Вкладка "Настройки"
        settings_tab = QWidget()
        settings_layout = QVBoxLayout(settings_tab)
        settings_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        settings_label = QLabel("Настройки")
        settings_label.setStyleSheet("color: #FFFFFF; font-size: 20px; font-weight: bold;")
        settings_layout.addWidget(settings_label, alignment=Qt.AlignmentFlag.AlignCenter)

        # Пример настроек (без логики Telegram бота)
        theme_label = QLabel("Тема интерфейса:")
        theme_label.setStyleSheet("color: #FFFFFF; font-size: 14px;")
        settings_layout.addWidget(theme_label, alignment=Qt.AlignmentFlag.AlignCenter)

        theme_btn = QPushButton("Сменить на светлую тему")
        theme_btn.setFixedWidth(200)
        theme_btn.setStyleSheet("""
            QPushButton {
                background-color: #2A3637;
                color: #FFFFFF;
                border: none;
                border-radius: 5px;
                padding: 10px;
            }
            QPushButton:hover {
                background-color: #3A4647;
            }
        """)
        theme_btn.clicked.connect(self.toggle_theme)
        settings_layout.addWidget(theme_btn, alignment=Qt.AlignmentFlag.AlignCenter)

        reset_btn = QPushButton("Сбросить настройки")
        reset_btn.setFixedWidth(200)
        reset_btn.setStyleSheet("""
            QPushButton {
                background-color: #FF5555;
                color: #FFFFFF;
                border: none;
                border-radius: 5px;
                padding: 10px;
            }
            QPushButton:hover {
                background-color: #FF7777;
            }
        """)
        reset_btn.clicked.connect(self.reset_settings)
        settings_layout.addWidget(reset_btn, alignment=Qt.AlignmentFlag.AlignCenter)

        self.tabs.addTab(settings_tab, "Настройки")

        main_menu_layout.addWidget(self.tabs)
        self.main_layout.addWidget(self.main_menu_widget)

        # Плавный переход между вкладками
        self.tabs.currentChanged.connect(self.animate_tab_change)

    def animate_tab_change(self, index):
        animation = QPropertyAnimation(self.tabs.widget(index), b"opacity")
        animation.setDuration(300)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        animation.start()

    def start_bot(self):
        setup_bot()
        start_label = QLabel("Бот запущен!")
        start_label.setStyleSheet("color: #00C4B4; font-size: 14px;")
        self.tabs.widget(0).layout().addWidget(start_label, alignment=Qt.AlignmentFlag.AlignCenter)

    def toggle_theme(self):
        # Пример переключения темы (можно доработать)
        sender = self.sender()
        if "Светлая" in sender.text():
            self.main_menu_widget.setStyleSheet("background-color: #FFFFFF; border-bottom-left-radius: 10px; border-bottom-right-radius: 10px;")
            sender.setText("Сменить на темную тему")
        else:
            self.main_menu_widget.setStyleSheet("background-color: #1E2A2B; border-bottom-left-radius: 10px; border-bottom-right-radius: 10px;")
            sender.setText("Сменить на светлую тему")

    def reset_settings(self):
        reset_label = QLabel("Настройки сброшены!")
        reset_label.setStyleSheet("color: #FF5555; font-size: 14px;")
        self.tabs.widget(1).layout().addWidget(reset_label, alignment=Qt.AlignmentFlag.AlignCenter)

    def open_telegram(self): 
        webbrowser.open("https://t.me/blesspub")

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle(QStyleFactory.create("Fusion"))

    # Настройка темной палитры
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(30, 42, 43))
    palette.setColor(QPalette.ColorRole.WindowText, Qt.GlobalColor.white)
    palette.setColor(QPalette.ColorRole.Base, QColor(42, 54, 55))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(30, 42, 43))
    palette.setColor(QPalette.ColorRole.ToolTipBase, Qt.GlobalColor.white)
    palette.setColor(QPalette.ColorRole.ToolTipText, Qt.GlobalColor.white)
    palette.setColor(QPalette.ColorRole.Text, Qt.GlobalColor.white)
    palette.setColor(QPalette.ColorRole.Button, QColor(42, 54, 55))
    palette.setColor(QPalette.ColorRole.ButtonText, Qt.GlobalColor.white)
    palette.setColor(QPalette.ColorRole.BrightText, Qt.GlobalColor.red)
    palette.setColor(QPalette.ColorRole.Link, QColor(0, 196, 180))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(0, 196, 180))
    palette.setColor(QPalette.ColorRole.HighlightedText, Qt.GlobalColor.black)
    app.setPalette(palette)

    window = BlesswareUI()
    window.show()
    sys.exit(app.exec())