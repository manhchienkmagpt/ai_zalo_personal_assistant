import re
from datetime import timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.db.models import ZONE, now, stamp
from app.memory.consolidator import digest
from app.memory.pii_guard import clean


def remind(store, user, arg):
    spec, _, body = arg.partition(" ")
    current = now()
    if m := re.fullmatch(r"([1-9]\d{0,3})([mhd])", spec):
        due = current + timedelta(minutes=int(m[1]) * {"m": 1, "h": 60, "d": 1440}[m[2]])
    elif re.fullmatch(r"(?:[01]?\d|2[0-3]):[0-5]\d", spec):
        h, m = map(int, spec.split(":"))
        due = current.replace(hour=h, minute=m, second=0, microsecond=0)
        if due <= current:
            due += timedelta(days=1)
    else:
        raise ValueError("Dùng /remind 20m Ôn bài hoặc /remind 21:00 Ôn bài")
    if not body.strip():
        raise ValueError("Thiếu nội dung nhắc.")
    with store.connect(True) as db:
        db.execute(
            "INSERT INTO reminders(user_id,due,text) VALUES(?,?,?)", (user, stamp(due), clean(body))
        )
    return "Sẽ nhắc lúc " + due.strftime("%H:%M %d/%m")


async def fire(brain):
    for item in brain.store.rows("SELECT * FROM reminders WHERE due<=?", (stamp(),)):
        uid = item["user_id"]
        if uid:
            if not brain.bot or uid not in brain.cfg.users:
                continue
            try:
                await brain.bot.bot.send_message(uid, item["text"])
            except Exception:
                continue
        await brain.hub.emit("reminder_fired", text=item["text"])
        with brain.store.connect(True) as db:
            db.execute("DELETE FROM reminders WHERE id=?", (item["id"],))


def start(brain):
    scheduler = AsyncIOScheduler(timezone=ZONE)

    async def weekly():
        text = await digest(brain.store, brain.client, True)
        await brain.hub.emit("reminder_fired", text=text)
        if brain.bot:
            for user in brain.cfg.users:
                await brain.bot.bot.send_message(user, text[:4000])

    scheduler.add_job(fire, "interval", seconds=5, args=[brain], max_instances=1)
    scheduler.add_job(weekly, "cron", day_of_week="sun", hour=20)
    scheduler.start()
    return scheduler
