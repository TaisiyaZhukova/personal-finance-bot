"""
Конфигурация проекта

Здесь находятся переменные окружения и общие настройки,
которые используются другими модулями бота
"""

import os
from zoneinfo import ZoneInfo

from dotenv import load_dotenv


# Загружаем переменные из файла .env
load_dotenv()


# Настройки Telegram-бота
BOT_TOKEN = os.getenv("BOT_TOKEN")
ALLOWED_USER_ID = int(os.getenv("ALLOWED_USER_ID"))
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET")


# Настройки Google Sheets
GOOGLE_CREDENTIALS_FILE = os.getenv("GOOGLE_CREDENTIALS_FILE")
SPREADSHEET_ID = os.getenv("SPREADSHEET_ID")


# Часовой пояс бота
MOSCOW_TZ = ZoneInfo("Europe/Moscow")