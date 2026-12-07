import asyncio
import logging
import requests
from PIL import Image, ImageDraw, ImageFont
from aiogram import Bot, Dispatcher, types, F
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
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
        draw.text((70, 455), "📍", font=font_emoji_large, fill=text_color)
        draw.text((130, 430), city_name, font=font_city, fill=text_color)
        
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
    #Берем фон, как для текущей погоды (например, облачный)
    time_suffix = "day" if is_day == 1 else "night"
    bg_path = f"cloudy_{time_suffix}.jpg" 
    
    try:
        img = Image.open(bg_path).resize((600, 800))
        
        # Затемнение фона
        overlay = Image.new('RGBA', img.size, (0, 0, 0, 0))
        draw_overlay = ImageDraw.Draw(overlay)
        draw_overlay.rectangle([(0, 0), (600, 800)], fill=(0, 0, 0, 80))
        img = Image.alpha_composite(img.convert('RGBA'), overlay).convert('RGB')

        # Карточка (сделаем её почти на весь экран)
        card_overlay = Image.new('RGBA', img.size, (0, 0, 0, 0))
        draw_card = ImageDraw.Draw(card_overlay)
        draw_card.rounded_rectangle([(20, 20), (580, 780)], radius=30, fill=(30, 30, 30, 200))

        # Свечение (как мы делали)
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
            font_title = ImageFont.truetype("C:/Windows/Fonts/seguisb.ttf", 45)
            font_text = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 28)
            font_emoji = ImageFont.truetype("C:/Windows/Fonts/seguiemj.ttf", 28)
        except IOError:
            font_title = ImageFont.load_default()
            font_text = ImageFont.load_default()
            font_emoji = ImageFont.load_default()

        text_color = "white"
        
        # Заголовок (рисуем эмодзи календаря отдельно!)
        draw.text((60, 80), "📅", font=font_emoji, fill=text_color) # Эмодзи календаря
        draw.text((110, 60), "Прогноз на 3 дня", font=font_title, fill=text_color) # Текст
        draw.text((50, 130), city_name, font=font_text, fill=text_color)

        # Рисуем данные для каждого дня
        start_y = 160 # Подняли чуть выше
        for i, day in enumerate(forecast_data):
            date = day["date"][5:].replace("-", ".")
            desc = day["desc"]
            t_max = day["t_max"]
            t_min = day["t_min"]
            
            # Рисуем день
            draw.text((50, start_y), f"{date}", font=font_title, fill=text_color)
            draw.text((50, start_y + 50), f"{desc}", font=font_text, fill=text_color)
            
            # Температура (эмодзи + текст)
            draw.text((50, start_y + 100), "🌡", font=font_emoji, fill=text_color)
            # Сдвинули текст правее (на 100) и чуть ниже эмодзи
            draw.text((90, start_y + 90), f"Днем: {t_max}°C | Ночью: {t_min}°C", font=font_text, fill=text_color)
            
            # Разделительная линия
            draw.line([(60, start_y + 140), (540, start_y + 140)], fill=(100, 100, 100), width=1)
            
            start_y += 180 

        img = img.crop((5, 5, 595, 795))
        output_path = "forecast_output.jpg"
        img.save(output_path)
        return output_path
    except Exception as e:
        print(f"Ошибка при создании картинки прогноза: {e}")
        return None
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

        # Создаем кнопки
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="🔄 Обновить", callback_data=f"refresh_{city_name}"),
                InlineKeyboardButton(text="📅 Прогноз", callback_data=f"forecast_{city_name}"),
                InlineKeyboardButton(text="📍 Другой город", callback_data="change_city")
            ]
        ])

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
            f"&forecast_days=3"
        )
        weather_data = requests.get(weather_url, timeout=10).json()
        daily = weather_data["daily"]
        
        # Собираем данные в список словарей для нашей функции рисования
        forecast_list = []
        for i in range(3):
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
        await message.answer("Не удалось получить прогноз. Попробуй позже.")

# --- ОБРАБОТКА НАЖАТИЙ НА КНОПКИ ---
@dp.callback_query()
async def handle_callback(callback: types.CallbackQuery):
    data = callback.data 

    if data == "change_city":
        await callback.message.answer("Напиши название нового города:")
        await callback.answer()

    elif data.startswith("refresh_"):
        # Вырезаем название города из строки "refresh_Москва"
        city_name = data.replace("refresh_", "")
        
        # Убираем "часики" загрузки с кнопки
        await callback.answer("Обновляю...")
        
        # Вызываем нашу главную функцию get_weather, но напрямую
        # Мы передаем ей искусственно созданный объект message, чтобы она работала
        await callback.message.delete() # Удаляем старое сообщение с кнопками
        await get_weather(callback.message, city_name)
    elif data.startswith("forecast_"):
        city_name = data.replace("forecast_", "")
        await callback.answer("Смотрю прогноз...")
        # Удаляем старое сообщение с текущей погодой, чтобы не засорять чат
        await callback.message.delete() 
        await get_forecast(callback.message, city_name)

# --- ЗАПУСК ---
async def main():
    print("Бот запущен! Напиши ему в Telegram.")
    await dp.start_polling(bot)

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())