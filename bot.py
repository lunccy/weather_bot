import asyncio
import logging
import requests
import json
import sqlite3
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from PIL import Image, ImageDraw, ImageFont
from aiogram import Bot, Dispatcher, types, F
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
from aiogram.filters import Command
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
import os
from dotenv import load_dotenv

load_dotenv() # Загружаем переменные из файла .env
TOKEN = os.getenv("BOT_TOKEN") # Берем токен оттуда
bot = Bot(token=TOKEN)
dp = Dispatcher()
last_viewed_city = "Москва" # Город по умолчанию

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

# --- ФУНКЦИИ ДЛЯ РАБОТЫ С ИЗБРАННЫМ ---
def load_favorites():
    try:
        with open("favorites.json", "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return [] # Если файла нет, возвращаем пустой список

def save_favorites(favorites):
    with open("favorites.json", "w", encoding="utf-8") as f:
        json.dump(favorites, f, ensure_ascii=False, indent=2)

        # --- БАЗА ДАННЫХ ДЛЯ ПОДПИСОК ---
def init_db():
    conn = sqlite3.connect("weather_bot.db")
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS subscriptions (
            user_id INTEGER PRIMARY KEY,
            city_name TEXT
        )
    """)
    conn.commit()
    conn.close()

def add_subscription(user_id, city_name):
    conn = sqlite3.connect("weather_bot.db")
    cursor = conn.cursor()
    cursor.execute("INSERT OR REPLACE INTO subscriptions (user_id, city_name) VALUES (?, ?)", (user_id, city_name))
    conn.commit()
    conn.close()

def remove_subscription(user_id):
    conn = sqlite3.connect("weather_bot.db")
    cursor = conn.cursor()
    cursor.execute("DELETE FROM subscriptions WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()

# --- ОСНОВНЫЕ ФУНКЦИИ БОТА ---
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    await message.answer("Привет! Напиши мне название города, и я скажу, какая там сейчас погода. 🌤")

def create_weather_image(city_name, temp, feels_like, weather_desc, code, is_day):
    time_suffix = "day" if is_day == 1 else "night"

    # 1. Выбор фона
    if code in [0, 1]: bg_path = f"sunny_{time_suffix}.jpg"
    elif code in [2, 3, 45, 48]: bg_path = f"cloudy_{time_suffix}.jpg"
    elif code in [51, 53, 55, 61, 63, 65, 80, 81, 82]: bg_path = f"rainy_{time_suffix}.jpg"
    elif code in [71, 73, 75, 77, 85, 86]: bg_path = f"snowy_{time_suffix}.jpg"
    else: bg_path = f"cloudy_{time_suffix}.jpg"

    try:
        img = Image.open(bg_path).resize((600, 800)) 
        
        # 2. Легкое затемнение всего фона (чтобы картинка не слепила)
        overlay = Image.new('RGBA', img.size, (0, 0, 0, 0))
        draw_overlay = ImageDraw.Draw(overlay)
        draw_overlay.rectangle([(0, 0), (600, 800)], fill=(0, 0, 0, 80))
        img = Image.alpha_composite(img.convert('RGBA'), overlay).convert('RGB')
        
        # 3. Создаем "карточку" (полупрозрачный прямоугольник) для текста
        # Используем отдельный слой для прозрачной карточки
        card_overlay = Image.new('RGBA', img.size, (0, 0, 0, 0))
        draw_card = ImageDraw.Draw(card_overlay)
        # Рисуем карточку внизу (координаты и заливка)
        draw_card.rounded_rectangle([(40, 400), (560, 770)], radius=30, fill=(30, 30, 30, 180))

        # 2. Затем рисуем рамку ПОВЕРХ плашки
        if is_day == 0:
            # Создаем плавное свечение с помощью 6 слоев, идущих внутрь
            # Каждый слой сдвигается на 1 пиксель внутрь и становится прозрачнее
            
            # 1. Самый яркий внешний контур (по краю)
            draw_card.rounded_rectangle(
                [(40, 400), (560, 770)], 
                radius=30, 
                outline=(216, 222, 230, 255), 
                width=2
            )
            
            # 2. Слой 1 внутрь
            draw_card.rounded_rectangle(
                [(41, 401), (559, 769)], 
                radius=29, 
                outline=(216, 222, 230, 180), 
                width=2
            )
            
            # 3. Слой 2 внутрь
            draw_card.rounded_rectangle(
                [(42, 402), (558, 768)], 
                radius=28, 
                outline=(216, 222, 230, 120), 
                width=2
            )
            
            # 4. Слой 3 внутрь
            draw_card.rounded_rectangle(
                [(43, 403), (557, 767)], 
                radius=27, 
                outline=(216, 222, 230, 70), 
                width=2
            )
            
            # 5. Слой 4 внутрь
            draw_card.rounded_rectangle(
                [(44, 404), (556, 766)], 
                radius=26, 
                outline=(216, 222, 230, 40), 
                width=2
            )
            
            # 6. Слой 5 внутрь (самый прозрачный)
            draw_card.rounded_rectangle(
                [(45, 405), (555, 765)], 
                radius=25, 
                outline=(216, 222, 230, 20), 
                width=2
            )
        
        # Накладываем карточку на фон
        img = Image.alpha_composite(img.convert('RGBA'), card_overlay).convert('RGB')
        
        draw = ImageDraw.Draw(img)

                # 4. Шрифты
        try:
            path_bold = "C:/Windows/Fonts/seguisb.ttf"
            path_regular = "C:/Windows/Fonts/segoeui.ttf"
            path_emoji = "C:/Windows/Fonts/seguiemj.ttf" # <--- Шрифт для эмодзи
            
            font_city = ImageFont.truetype(path_bold, 60)
            font_temp = ImageFont.truetype(path_bold, 90)
            font_small = ImageFont.truetype(path_regular, 35)
            
            # Отдельный шрифт для эмодзи (чуть большего размера, т.к. они выглядят мельче)
            font_emoji_large = ImageFont.truetype(path_emoji, 50)
            font_emoji_small = ImageFont.truetype(path_emoji, 40)
        except IOError:
            font_city = ImageFont.load_default()
            font_temp = ImageFont.load_default()
            font_small = ImageFont.load_default()
            font_emoji_large = ImageFont.load_default()
            font_emoji_small = ImageFont.load_default()

        text_color = "white"

        # 5. Рисуем эмодзи отдельно от текста
        # Город (эмодзи опустили на Y=442, чтобы он был ровно с текстом)
        draw.text((60, 455), "📍", font=font_emoji_large, fill=text_color)
        draw.text((120, 430), city_name, font=font_city, fill=text_color)
        
        # Температура
        draw.text((70, 510), f"{temp}°C", font=font_temp, fill=text_color)
        
        # Ощущается (опустили ниже, на Y=660)
        draw.text((60, 670), "🌡", font=font_emoji_small, fill=text_color)
        draw.text((120, 660), f"Ощущается как {feels_like}°C", font=font_small, fill=text_color)
        
        # Погода (опустили еще ниже, на Y=730)
        draw.text((60, 710), "☁️", font=font_emoji_small, fill=text_color)
        draw.text((120, 700), weather_desc, font=font_small, fill=text_color)

        output_path = "weather_output.jpg"

        # Обрезаем по 2 пикселя с каждой стороны, чтобы убрать артефакты
        img = img.crop((6, 6, 594, 794)) 
        img.save(output_path)
        return output_path
    except Exception as e:
        print(f"Ошибка при создании картинки: {e}")
        return None
    
def create_forecast_image(city_name, forecast_data, is_day):
    time_suffix = "day" if is_day == 1 else "night"
    bg_path = f"cloudy_{time_suffix}.jpg" 
    
    try:
        img = Image.open(bg_path).resize((600, 800))
        
        # Затемнение фона
        overlay = Image.new('RGBA', img.size, (0, 0, 0, 0))
        draw_overlay = ImageDraw.Draw(overlay)
        draw_overlay.rectangle([(0, 0), (600, 800)], fill=(0, 0, 0, 80))
        img = Image.alpha_composite(img.convert('RGBA'), overlay).convert('RGB')

        # Карточка
        card_overlay = Image.new('RGBA', img.size, (0, 0, 0, 0))
        draw_card = ImageDraw.Draw(card_overlay)
        draw_card.rounded_rectangle([(20, 20), (580, 780)], radius=30, fill=(30, 30, 30, 200))

        # Свечение (если ночь)
        if is_day == 0:
            for i, alpha in enumerate([255, 180, 120, 70, 40, 20]):
                offset = i
                draw_card.rounded_rectangle(
                    [(20+offset, 20+offset), (580-offset, 780-offset)], 
                    radius=30-i, 
                    outline=(160, 210, 255, alpha), 
                    width=2
                )
        
        img = Image.alpha_composite(img.convert('RGBA'), card_overlay).convert('RGB')
        draw = ImageDraw.Draw(img)

        # Шрифты
        try:
            font_title = ImageFont.truetype("C:/Windows/Fonts/seguisb.ttf", 40)
            font_text = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 26)
            font_date = ImageFont.truetype("C:/Windows/Fonts/seguisb.ttf", 30)
            font_emoji = ImageFont.truetype("C:/Windows/Fonts/seguiemj.ttf", 35)
        except IOError:
            font_title = ImageFont.load_default()
            font_text = ImageFont.load_default()
            font_date = ImageFont.load_default()
            font_emoji = ImageFont.load_default()

        text_color = "white"
        
        # Заголовок
        draw.text((60, 60), "🗓", font=font_emoji, fill=text_color)
        draw.text((110, 45), "Прогноз на неделю", font=font_title, fill=text_color)
        draw.text((60, 100), city_name, font=font_date, fill=(200, 200, 200))

        # Рисуем данные в две колонки
        # Левая колонка начинается с X=60, правая с X=320
        start_y = 160
        col_width = 260
        
        for i, day in enumerate(forecast_data):
            # Определяем колонку и строку
            col = i % 2
            row = i // 2
            
            x = 60 if col == 0 else 60 + col_width + 20
            y = start_y + (row * 140) # Отступ 140 пикселей между днями
            
            # Берем год-месяц-день и меняем порядок на день.месяц
            raw_date = day["date"] 
            day_part = raw_date[8:10]   # Берем только день (индексы 8 и 9)
            month_part = raw_date[5:7]  # Берем только месяц (индексы 5 и 6)
            date = f"{day_part}.{month_part}"
            desc = day["desc"]
            t_max = day["t_max"]
            t_min = day["t_min"]
            
            # Рисуем дату
            draw.text((x, y), f"{date}", font=font_date, fill=(200, 200, 200))
            
            # Рисуем описание (обрезаем, если слишком длинное)
            short_desc = desc if len(desc) < 15 else desc[:12] + "..."
            draw.text((x, y + 35), f"{short_desc}", font=font_text, fill=text_color)
            
            # Рисуем эмодзи солнца/луны и температуру
            draw.text((x - 10, y + 90), "☀️", font=font_emoji, fill=text_color)
            draw.text((x + 40, y + 90), f"{t_max}°C", font=font_text, fill=text_color)
            
            draw.text((x + 110, y + 90), "🌙", font=font_emoji, fill=text_color)
            draw.text((x + 165, y + 90), f"{t_min}°C", font=font_text, fill=text_color)

        # Обрезка краев
        img = img.crop((5, 5, 595, 795)) 
        
        output_path = "forecast_output.jpg"
        img.save(output_path)
        return output_path
    except Exception as e:
        print(f"Ошибка при создании картинки прогноза: {e}")
        return None

@dp.message(Command("geo"))
async def cmd_geo(message: types.Message):
    # Создаем кнопку, которая запрашивает геопозицию
    kb = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📍 Отправить геопозицию", request_location=True)]
        ],
        resize_keyboard=True,
        one_time_keyboard=True # Клавиатура исчезнет после нажатия
    )
    await message.answer("Нажми на кнопку внизу, чтобы поделиться своим местоположением:", reply_markup=kb)

@dp.message(F.location)
async def get_weather_by_location(message: types.Message):
    lat = message.location.latitude
    lon = message.location.longitude
    
    await message.answer(f"Ищу погоду по твоим координатам... ⏳", reply_markup=types.ReplyKeyboardRemove())
    
    # Вызываем функцию, которую мы напишем на следующем шаге, передавая ей координаты
    await get_weather_by_coords(message, lat, lon)

async def get_weather_by_coords(message: types.Message, lat: float, lon: float):
    try:
        # 1. Сразу запрашиваем погоду по координатам (без геокодинга)
        weather_url = (
            f"https://api.open-meteo.com/v1/forecast?"
            f"latitude={lat}&longitude={lon}"
            f"&current=temperature_2m,apparent_temperature,weather_code,is_day"
            f"&timezone=auto"
        )
        weather_response = requests.get(weather_url, timeout=10)
        weather_data = weather_response.json()

        # 2. Вытаскиваем данные (как в обычной функции)
        current = weather_data["current"]
        temp = current["temperature_2m"]
        feels_like = current["apparent_temperature"]
        code = current["weather_code"]
        is_day = current["is_day"]
        
        weather_desc = get_weather_description(code)

        # 3. Получаем название города по координатам (обратный геокодинг)
        # Нам нужно имя для заголовка карточки. Используем Open-Meteo Geocoding
        geo_url = f"https://geocoding-api.open-meteo.com/v1/search?latitude={lat}&longitude={lon}&count=1&language=ru&format=json"
        geo_data = requests.get(geo_url, timeout=10).json()
        
        # Если сервер не нашел название города по координатам (такое бывает), 
        # просто пишем "Текущее местоположение"
        if "results" in geo_data and len(geo_data["results"]) > 0:
            city_name = geo_data["results"][0]["name"]
        else:
            city_name = "Текущее место"

        # 4. Формируем текст
        result_text = (
            f"📍 <b>Город:</b> {city_name}\n"
            f"🌡 <b>Температура:</b> {temp}°C (ощущается как {feels_like}°C)\n"
            f"☁️ <b>Погода:</b> {weather_desc}"
        )

        # 5. Создаем кнопки в два столбца
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="🔄 Обновить", callback_data=f"refresh_coords_{lat}_{lon}"),
                InlineKeyboardButton(text="📅 Прогноз", callback_data=f"forecast_coords_{lat}_{lon}")
            ],
            [
                InlineKeyboardButton(text="⭐ В избранное", callback_data=f"addfav_{city_name}"),
                InlineKeyboardButton(text="📍 Другой город", callback_data="change_city")
            ],
            [
                InlineKeyboardButton(text="📋 Мои избранные", callback_data=f"show_favorites_{city_name}"),
                InlineKeyboardButton(text="⬅️ Назад", callback_data=f"back_to_{last_viewed_city}")
            ]
        ])

        # 6. Генерируем картинку
        image_path = create_weather_image(city_name, temp, feels_like, weather_desc, code, is_day)

        if image_path:
            from aiogram.types import FSInputFile
            photo = FSInputFile(image_path)
            
            await message.answer_photo(
                photo=photo,
                caption=result_text,
                parse_mode="HTML",
                reply_markup=keyboard
            )
            import os
            os.remove(image_path)
        else:
            await message.answer(result_text, parse_mode="HTML", reply_markup=keyboard)

    except Exception as e:
        print(f"Ошибка: {e}")
        # Если прогноз не удался, даем кнопку вернуться
        back_kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Назад к погоде", callback_data=f"refresh_coords_{lat}_{lon}")]
        ])
        await message.answer("Не удалось получить прогноз. Попробуй позже.", reply_markup=back_kb)
    
@dp.message()
async def get_weather(message: types.Message, city: str = None):
    # Если город передан напрямую (из кнопки), берем его.
    # Если нет (пользователь написал текст), берем из сообщения.
    if city is None:
        city = message.text.strip()
        city = city.capitalize()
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
        global last_viewed_city
        last_viewed_city = city_name # Запоминаем, какой город смотрели

        # 2. Получаем погоду по координатам
        weather_url = (
            f"https://api.open-meteo.com/v1/forecast?"
            f"latitude={lat}&longitude={lon}"
            f"&current=temperature_2m,apparent_temperature,weather_code,is_day"
            f"&daily=temperature_2m_max,temperature_2m_min,weather_code"
            f"&timezone=auto"
            f"&forecast_days=3"
        )
        weather_response = requests.get(weather_url, timeout=10)
        weather_data = weather_response.json()

        # 3. Вытаскиваем данные
        current = weather_data["current"]
        temp = current["temperature_2m"]
        feels_like = current["apparent_temperature"]
        code = current["weather_code"] 
        is_day = current["is_day"]

        # ВОТ ЭТА ПЕРЕМЕННАЯ ТЕРЯЛАСЬ РАНЬШЕ:
        code = current["weather_code"] 
        
        # 4. Расшифровываем
        weather_desc = get_weather_description(code)

                # Формируем красивый текст
        result_text = (
            f"📍 <b>Город:</b> {city_name}\n"
            f"🌡 <b>Температура:</b> {temp}°C (ощущается как {feels_like}°C)\n"
            f"☁️ <b>Погода:</b> {weather_desc}"
        )

        # Загружаем избранные города
        favs = load_favorites()
        
        # Создаем кнопки в два столбца
        keyboard_buttons = [
            [
                InlineKeyboardButton(text="🔄 Обновить", callback_data=f"refresh_{city_name}"),
                InlineKeyboardButton(text="📅 Прогноз", callback_data=f"forecast_{city_name}")
            ],
            [
                InlineKeyboardButton(text="⭐ В избранное", callback_data=f"addfav_{city_name}"),
                InlineKeyboardButton(text="📍 Другой город", callback_data="change_city")
            ],
            [
                InlineKeyboardButton(text="🌍 Моя гео", callback_data=f"get_geo_{city_name}"),
                InlineKeyboardButton(text="📋 Мои избранные", callback_data=f"show_favorites_{city_name}")
            ],
            [
                InlineKeyboardButton(text="🔔 Подписаться на утро", callback_data=f"sub_{city_name}")
            ]
        ]

        keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)

        # Генерируем картинку (с учетом дня/ночи)
        image_path = create_weather_image(city_name, temp, feels_like, weather_desc, code, is_day)

        if image_path:
            # Отправляем локальный файл
            from aiogram.types import FSInputFile
            photo = FSInputFile(image_path)
            
            await message.answer_photo(
                photo=photo,
                caption=result_text,
                parse_mode="HTML",
                reply_markup=keyboard
            )
            # Удаляем временный файл, чтобы не засорять папку
            import os
            os.remove(image_path)
        else:
            # Если картинку создать не удалось, шлем просто текст
            await message.answer(result_text, parse_mode="HTML", reply_markup=keyboard)

    except Exception as e:
        print(f"Ошибка: {e}")
        await message.answer("Сервис погоды временно недоступен. Попробуй позже.")

async def get_forecast(message: types.Message, city_name: str):
    await message.answer(f"Смотрю прогноз для {city_name}... ⏳")
    
    try:
        geo_url = f"https://geocoding-api.open-meteo.com/v1/search?name={city_name}&count=1&language=ru&format=json"
        geo_data = requests.get(geo_url, timeout=10).json()
        
        if "results" not in geo_data or len(geo_data["results"]) == 0:
            await message.answer(f"Не удалось найти город '{city_name}'.")
            return
            
        location = geo_data["results"][0]
        lat, lon = location["latitude"], location["longitude"]
        display_name = location["name"]

        weather_url = (
            f"https://api.open-meteo.com/v1/forecast?"
            f"latitude={lat}&longitude={lon}"
            f"&daily=temperature_2m_max,temperature_2m_min,weather_code"
            f"&timezone=auto"
            f"&forecast_days=7"
        )
        weather_data = requests.get(weather_url, timeout=10).json()
        daily = weather_data["daily"]
        
        # Собираем данные в список словарей для нашей функции рисования
        forecast_list = []
        for i in range(7):
            code = daily["weather_code"][i]
            forecast_list.append({
                "date": daily["time"][i],
                "desc": get_weather_description(code),
                "t_max": daily["temperature_2m_max"][i],
                "t_min": daily["temperature_2m_min"][i]
            })

        # Определяем день/ночь для выбора фона (берем текущее значение)
        is_day = weather_data["current"]["is_day"] if "current" in weather_data else 1

        # Генерируем картинку
        image_path = create_forecast_image(display_name, forecast_list, is_day)

        if image_path:
            from aiogram.types import FSInputFile
            photo = FSInputFile(image_path)
            
            # Создаем кнопку "Назад"
            back_keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="⬅️ Назад", callback_data=f"refresh_{display_name}")]
            ])
            
            await message.answer_photo(
                photo=photo,
                caption=f"Прогноз для {display_name}",
                reply_markup=back_keyboard
            )
            import os
            os.remove(image_path)
        else:
            await message.answer("Не удалось создать картинку прогноза.")

    except Exception as e:
        print(f"Ошибка: {e}")
        # Если прогноз не удался, даем кнопку вернуться
        back_kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Назад к погоде", callback_data=f"refresh_{city_name}")]
        ])
        await message.answer("Не удалось получить прогноз. Попробуй позже.", reply_markup=back_kb)

async def get_forecast_by_coords(message: types.Message, lat: float, lon: float):
    await message.answer(f"Смотрю прогноз по твоим координатам... ⏳")
    
    try:
        # 1. Запрашиваем прогноз (сразу по координатам)
        weather_url = (
            f"https://api.open-meteo.com/v1/forecast?"
            f"latitude={lat}&longitude={lon}"
            f"&daily=temperature_2m_max,temperature_2m_min,weather_code"
            f"&timezone=auto"
            f"&forecast_days=7"
        )
        weather_data = requests.get(weather_url, timeout=10).json()
        daily = weather_data["daily"]
        
        # 2. Собираем данные
        forecast_list = []
        for i in range(7):
            code = daily["weather_code"][i]
            forecast_list.append({
                "date": daily["time"][i],
                "desc": get_weather_description(code),
                "t_max": daily["temperature_2m_max"][i],
                "t_min": daily["temperature_2m_min"][i]
            })

        # 3. Генерируем картинку
        is_day = 1
        image_path = create_forecast_image("Текущее местоположение", forecast_list, is_day)

        # 4. Отправляем с кнопкой Назад
        if image_path:
            from aiogram.types import FSInputFile
            photo = FSInputFile(image_path)
            
            # Кнопка НАЗАД (возвращает к координатам)
            back_keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="⬅️ Назад", callback_data=f"refresh_coords_{lat}_{lon}")]
            ])
            
            await message.answer_photo(photo=photo, caption="Прогноз по твоим координатам", reply_markup=back_keyboard)
            import os
            os.remove(image_path)
        else:
            # Если картинка не создалась, все равно даем кнопку
            back_keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="⬅️ Назад", callback_data=f"refresh_coords_{lat}_{lon}")]
            ])
            await message.answer("Не удалось создать картинку.", reply_markup=back_keyboard)

    except Exception as e:
        print(f"Ошибка прогноза по координатам: {e}")
        # 5. ЖЕЛЕЗОБЕТОННЫЙ ЗАПАСНОЙ ВАРИАНТ: если все упало, даем кнопку возврата
        back_kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Назад к погоде", callback_data=f"refresh_coords_{lat}_{lon}")]
        ])
        await message.answer("Не удалось получить прогноз по координатам. Попробуй позже.", reply_markup=back_kb)

async def show_favorites_menu(message: types.Message, current_city: str = "Москва"):
    favs = load_favorites() 
    
    keyboard_buttons = []
    
    if favs:
        for i in range(0, len(favs), 2):
            row = [InlineKeyboardButton(text=f"📍 {c}", callback_data=f"refresh_{c}") for c in favs[i:i+2]]
            keyboard_buttons.append(row)
    else:
        keyboard_buttons.append([InlineKeyboardButton(text="Список пуст", callback_data="noop")])

    # Кнопка "Назад" теперь передает город, из которого мы пришли
    keyboard_buttons.append([
        InlineKeyboardButton(text="⬅️ Назад", callback_data=f"back_to_{current_city}")
    ])
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)
    
    text = "⭐ <b>Твои избранные города:</b>\nВыбери город:" if favs else "У тебя пока нет избранных городов."
    await message.delete()
    await message.answer(text, parse_mode="HTML", reply_markup=keyboard)

# --- ОБРАБОТКА НАЖАТИЙ НА КНОПКИ ---
@dp.callback_query()
async def handle_callback(callback: types.CallbackQuery):
    data = callback.data 

    if data == "change_city":
        await callback.message.answer("Напиши название нового города:")
        await callback.answer()

    elif data.startswith("refresh_coords_"):
        # Сначала проверяем координаты (так как их префикс длиннее)
        coords = data.replace("refresh_coords_", "").split("_")
        lat, lon = float(coords[0]), float(coords[1])
        
        await callback.answer("Обновляю...")
        await callback.message.delete()
        await get_weather_by_coords(callback.message, lat, lon)

    elif data.startswith("refresh_"):
        # Вырезаем название города из строки "refresh_Москва"
        city_name = data.replace("refresh_", "")
        
        await callback.answer("Обновляю...")
        await callback.message.delete() # Удаляем старое сообщение
        await get_weather(callback.message, city_name) # Обновляем погоду для города
        
    elif data.startswith("show_favorites_"):
        # Вырезаем название города
        current_city = data.replace("show_favorites_", "")
        await callback.answer()
        # Передаем город в функцию меню
        await show_favorites_menu(callback.message, current_city) 

    elif data.startswith("back_to_"):
        # Вырезаем название города (если оно есть)
        city_name = data.replace("back_to_", "")
        
        await callback.answer()
        await callback.message.delete()
        
        # Если название пустое (это была кнопка "Назад" из геолокации)
        if not city_name or city_name == "main":
            # Возвращаемся к Москве (или к любому городу по умолчанию)
            await get_weather(callback.message, "Москва")
        else:
            # Возвращаемся к конкретному городу (из избранного)
            await get_weather(callback.message, city_name)

    elif data.startswith("addfav_"):
        city_name = data.replace("addfav_", "")
        favs = load_favorites()
        
        if city_name not in favs:
            favs.append(city_name)
            save_favorites(favs)
            await callback.answer("Город добавлен! ⭐")
        else:
            await callback.answer("Город уже в избранном!")
        
        # Возвращаемся к текущей погоде, чтобы пользователь видел карточку
        await callback.message.delete()
        await get_weather(callback.message, city_name)

    elif data.startswith("sub_"):
        city_name = data.replace("sub_", "")
        user_id = callback.from_user.id
        
        add_subscription(user_id, city_name)
        await callback.answer("Вы подписаны! 🌅", show_alert=True)
        
        # Кнопка отписки
        unsubscribe_kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔕 Отписаться", callback_data="unsub")]
        ])
        await callback.message.answer(f"Отлично! Я буду присылать погоду для **{city_name}** каждый день в 8:00 утра.", reply_markup=unsubscribe_kb)

    elif data == "unsub":
        user_id = callback.from_user.id
        remove_subscription(user_id)
        await callback.answer("Вы отписались от рассылки.", show_alert=True)
        await callback.message.delete()

    elif data == "noop":
        await callback.answer("Тут пока пусто.")

    elif data.startswith("forecast_") and not data.startswith("forecast_coords_"):
        city_name = data.replace("forecast_", "")
        await callback.answer("Смотрю прогноз...")
        await callback.message.delete() 
        await get_forecast(callback.message, city_name)

    elif data.startswith("forecast_coords_"):
        # Достаем координаты
        coords = data.replace("forecast_coords_", "").split("_")
        lat, lon = float(coords[0]), float(coords[1])
        
        await callback.answer("Смотрю прогноз...")
        await callback.message.delete()
        # Вызываем функцию прогноза по координатам
        await get_forecast_by_coords(callback.message, lat, lon)

    elif data.startswith("get_geo_"):
        # Вырезаем город, из которого пришли
        last_city = data.replace("get_geo_", "")
        
        await callback.answer()
        await callback.message.delete()
        
        # Показываем клавиатуру ТОЛЬКО с кнопкой отправки гео
        kb = ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text="📍 Отправить", request_location=True)]],
            resize_keyboard=True,
            one_time_keyboard=True
        )
        
        await callback.message.answer(
            "Нажми на кнопку внизу, чтобы поделиться местоположением:", 
            reply_markup=kb
        )

async def send_weather_to_user(user_id, city_name):
    try:
        # 1. Получаем координаты
        geo_url = f"https://geocoding-api.open-meteo.com/v1/search?name={city_name}&count=1&language=ru&format=json"
        geo_response = requests.get(geo_url, timeout=10)
        geo_data = geo_response.json()

        if "results" not in geo_data or len(geo_data["results"]) == 0:
            return False # Город не найден

        location = geo_data["results"][0]
        lat, lon = location["latitude"], location["longitude"]
        display_name = location["name"]

        # 2. Получаем погоду
        weather_url = (
            f"https://api.open-meteo.com/v1/forecast?"
            f"latitude={lat}&longitude={lon}"
            f"&current=temperature_2m,apparent_temperature,weather_code,is_day"
            f"&timezone=auto"
        )
        weather_data = requests.get(weather_url, timeout=10).json()
        
        current = weather_data["current"]
        temp = current["temperature_2m"]
        feels_like = current["apparent_temperature"]
        code = current["weather_code"]
        is_day = current["is_day"]
        weather_desc = get_weather_description(code)

        # 3. Генерируем картинку
        image_path = create_weather_image(display_name, temp, feels_like, weather_desc, code, is_day)

        if image_path:
            from aiogram.types import FSInputFile
            photo = FSInputFile(image_path)
            
            # Отправляем напрямую пользователю по его ID
            await bot.send_photo(
                chat_id=user_id,
                photo=photo,
                caption=f"Доброе утро! ☀️\nПогода в городе <b>{display_name}</b>",
                parse_mode="HTML"
            )
            import os
            os.remove(image_path)
            return True
    except Exception as e:
        print(f"Ошибка при отправке рассылки для {city_name}: {e}")
        return False

async def send_morning_weather():
    print("Запущена утренняя рассылка...")
    conn = sqlite3.connect("weather_bot.db")
    cursor = conn.cursor()
    cursor.execute("SELECT user_id, city_name FROM subscriptions")
    subs = cursor.fetchall()
    conn.close()

    for user_id, city_name in subs:
        # Вызываем нашу новую функцию для каждого подписчика
        await send_weather_to_user(user_id, city_name)

# --- ЗАПУСК ---
from aiohttp import web # Добавь этот импорт в самом верху, если его нет

async def web_server():
    async def handle(request):
        return web.Response(text="Bot is alive!")
    
    app = web.Application()
    app.router.add_get("/", handle)
    runner = web.AppRunner(app)
    await runner.setup()
    # Render сам подставит нужный порт в переменную PORT
    port = int(os.environ.get("PORT", 8080))
    site = web.TCPSite(runner, '0.0.0.0', port)
    await site.start()

async def main():
    init_db()
    
    scheduler = AsyncIOScheduler()
    scheduler.add_job(send_morning_weather, 'cron', hour=8, minute=0)
    scheduler.start()
    
    # Запускаем веб-сервер и бота одновременно
    await asyncio.gather(
        web_server(),
        dp.start_polling(bot)
    )

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())