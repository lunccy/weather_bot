import asyncio
import logging
import requests
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command

TOKEN = "9269175173:AAE1_OPadq_zL2OUnOlBtc49gBd2tqMHdMw"

bot = Bot(token=TOKEN)
dp = Dispatcher()

# --- ВСПОМОГАТЕЛЬНАЯ ФУНКЦИЯ (Должна быть выше, чем get_weather) ---
def get_weather_description(code):
    """Переводит числовой код погоды Open-Meteo в текст"""
    weather_codes = {
        0: "Ясно", 1: "Преимущественно ясно", 2: "Переменная облачность", 3: "Пасмурно",
        45: "Туман", 48: "Осадочный туман",
        51: "Слабая морось", 53: "Умеренная морось", 55: "Плотная морось",
        56: "Слабая ледяная морось", 57: "Плотная ледяная морось",
        61: "Слабый дождь", 63: "Умеренный дождь", 65: "Сильный дождь",
        66: "Слабый ледяной дождь", 67: "Сильный ледяной дождь",
        71: "Слабый снег", 73: "Умеренный снег", 75: "Сильный снег",
        77: "Снежные зерна",
        80: "Слабый ливень", 81: "Умеренный ливень", 82: "Сильный ливень",
        85: "Слабый снегопад", 86: "Сильный снегопад",
        95: "Гроза", 96: "Гроза с небольшим градом", 99: "Гроза с сильным градом"
    }
    return weather_codes.get(code, "Неизвестно")

# --- ОСНОВНЫЕ ФУНКЦИИ БОТА ---
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    await message.answer("Привет! Напиши мне название города, и я скажу, какая там сейчас погода. 🌤")

@dp.message()
async def get_weather(message: types.Message):
    city = message.text.strip()
    await message.answer(f"Ищу погоду для города: {city}... ⏳")
    
    try:
        # 1. Получаем координаты города
        geo_url = f"https://geocoding-api.open-meteo.com/v1/search?name={city}&count=1&language=ru&format=json"
        geo_response = requests.get(geo_url, timeout=10)
        geo_data = geo_response.json()

        if "results" not in geo_data:
            await message.answer(f"Не удалось найти город '{city}'. Попробуй написать по-другому.")
            return

        location = geo_data["results"][0]
        lat = location["latitude"]
        lon = location["longitude"]
        city_name = location["name"]

        # 2. Получаем погоду по координатам
        weather_url = (
            f"https://api.open-meteo.com/v1/forecast?"
            f"latitude={lat}&longitude={lon}"
            f"&current=temperature_2m,apparent_temperature,weather_code"
            f"&timezone=auto"
        )
        weather_response = requests.get(weather_url, timeout=10)
        weather_data = weather_response.json()

        # 3. Вытаскиваем данные
        current = weather_data["current"]
        temp = current["temperature_2m"]
        feels_like = current["apparent_temperature"]
        
        # ВОТ ЭТА ПЕРЕМЕННАЯ ТЕРЯЛАСЬ РАНЬШЕ:
        code = current["weather_code"] 
        
        # 4. Расшифровываем
        weather_desc = get_weather_description(code)

        result_text = (
            f"📍 **Город:** {city_name}\n"
            f"🌡 **Температура:** {temp}°C (ощущается как {feels_like}°C)\n"
            f"☁️ **Погода:** {weather_desc}"
        )

        await message.answer(result_text, parse_mode="Markdown")

    except Exception as e:
        print(f"Ошибка: {e}")
        await message.answer("Сервис погоды временно недоступен. Попробуй позже.")

# --- ЗАПУСК ---
async def main():
    print("Бот запущен! Напиши ему в Telegram.")
    await dp.start_polling(bot)

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())