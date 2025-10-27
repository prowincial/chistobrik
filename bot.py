import asyncio, json, random
from datetime import datetime, date
from aiogram import Bot, Dispatcher
from aiogram.filters import Command
from aiogram.types import Message
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from config import TOKEN, USERS
from enum import Enum

DATA_FILE = "data.json"

bot = Bot(TOKEN)
dp = Dispatcher()
scheduler = AsyncIOScheduler()

# Последовательность циклов
TASK_CYCLE = [
    ["weekly", "biweekly", "monthly"],
    ["weekly"],
    ["weekly", "biweekly"],
    ["weekly"]
]


# ------------------ Работа с JSON ------------------
def load_data():
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {"tasks": {}, "history": []}


def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def get_cycle_index(data):
    return data.get("cycle_index", 0)


def set_cycle_index(data, idx):
    data["cycle_index"] = idx


def should_assign_task(task, freq_types, today=None):
    if today is None:
        today = date.today()
    # freq может быть в задаче или определяться по родительскому ключу
    freq = task.get("freq") or task.get("_parent_freq", "weekly")
    return freq in freq_types


# ------------------ Распределение задач ------------------
async def assign_and_send_tasks():
    data = load_data()
    today = date.today()
    # Получаем текущий цикл
    cycle_index = get_cycle_index(data)
    freq_types = TASK_CYCLE[cycle_index % len(TASK_CYCLE)]

    # Собираем задачи только нужных типов
    tasks = []
    for parent_freq, task_list in data["tasks"].items():
        for task in task_list:
            # freq может быть в задаче или определяться по родительскому ключу
            if "freq" not in task:
                task = dict(task)
                task["_parent_freq"] = parent_freq
            if should_assign_task(task, freq_types, today):
                tasks.append(task)

    # Prepare assignments dict for each user
    assignments = {user: [] for user in USERS.keys()}
    unassigned_tasks = []
    for task in tasks:
        assigned_to = task.get("assigned_to")
        if assigned_to in USERS:
            assignments[assigned_to].append(task["name"])
        else:
            unassigned_tasks.append(task["name"])
    random.shuffle(unassigned_tasks)
    user_list = list(USERS.keys())
    user_count = len(user_list)
    for idx, task_name in enumerate(unassigned_tasks):
        user = user_list[idx % user_count]
        assignments[user].append(task_name)

    # сохраняем историю
    data["history"].append({
        "date": datetime.now().strftime("%Y-%m-%d"),
        "assignments": assignments
    })
    # обновляем индекс цикла
    set_cycle_index(data, (cycle_index + 1) % len(TASK_CYCLE))
    save_data(data)

    # рассылаем сообщения
    for user, user_tasks in assignments.items():
        msg = f"🧹 Привет, {user}!\nТвои задачи на выходные:\n"
        msg += "\n".join(f"• {t}" for t in user_tasks)
        await bot.send_message(USERS[user], msg)


async def send_reminder_and_tasks():
    data = load_data()
    # Найти последнюю запись истории (пятничные задачи)
    last_assignment = None
    if data.get("history"):
        last_assignment = data["history"][-1]
    # Формируем сообщение для каждого пользователя
    for user, user_id in USERS.items():
        msg = "🌞 Доброе утро!\nСделал ли ты свои дела?\n\n"
        if last_assignment and user in last_assignment["assignments"]:
            msg += "Вот твой список задач с пятницы:\n"
            msg += "\n".join(f"• {t}" for t in last_assignment["assignments"][user])
        else:
            msg += "Задачи не найдены."
        await bot.send_message(user_id, msg)


async def cleanup_history():
    data = load_data()
    max_records = 10
    history = data.get("history", [])
    if len(history) > max_records:
        data["history"] = history[-max_records:]
        save_data(data)


# ------------------ Команды бота ------------------
@dp.message(Command("start"))
async def start(msg: Message):
    await msg.answer(
        "Привет! Я бот для уборки 🧽\n"
        "Каждый четверг я пришлю задачи на выходные.\n"
        "Если хочешь узнать свой Telegram ID — напиши /id"
    )


@dp.message(Command("id"))
async def send_my_id(msg: Message):
    user = msg.from_user
    user_id = user.id
    username = user.username or user.full_name
    await msg.answer(f"Твой Telegram ID: `{user_id}`", parse_mode="Markdown")


# async def main():
#     scheduler.add_job(assign_and_send_tasks, "cron", day_of_week="fri", hour=9)
#     scheduler.add_job(send_reminder_and_tasks, "cron", day_of_week="sun", hour=9)
#     scheduler.start()
#     await dp.start_polling(bot)

async def main():
    scheduler.add_job(assign_and_send_tasks, "interval", minutes=1)
    scheduler.add_job(send_reminder_and_tasks, "interval", minutes=1, seconds=5)
    scheduler.add_job(cleanup_history, "cron", day_of_week="sun", hour=23)
    scheduler.start()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
