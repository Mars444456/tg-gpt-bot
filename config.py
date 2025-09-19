import os
from dotenv import load_dotenv

load_dotenv()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
SUBSCRIPTION_RUB = int(os.getenv("SUBSCRIPTION_RUB", "250"))
FREE_IMAGES_PER_DAY = int(os.getenv("FREE_IMAGES_PER_DAY", "1"))
FREE_PHOTOS_PER_DAY = int(os.getenv("FREE_PHOTOS_PER_DAY", "2"))
