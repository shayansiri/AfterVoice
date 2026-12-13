import asyncio
import fcntl
import getpass
import json
import logging
import os
import re
import sys
import time
import uuid
from pathlib import Path

from queue_db import Queue
from telethon import Button, TelegramClient, events, types

HOME = Path(__file__).resolve().parent
DATA = HOME / "private"
CONF = DATA / "settings.json"
MENU = [
    ["Status", "Turn on", "Stop"],
    ["First message", "Second message", "Preview"],
    ["Read delay", "Send delay"],
    ["Skipped chats", "Skip a chat", "Restore a chat"],
    ["Switch account", "Cancel"],
]
KEYS = [[Button.text(s, resize=True) for s in row] for row in MENU]
ACTIONS = dict(
    zip(
        sum(MENU, []),
        "status on off a b preview read wait list add remove swap cancel".split(),
    )
)


def candidate(e, owner, bot):
    return (
        e.is_private
        and e.out
        and e.voice
        and not e.fwd_from
        and e.chat_id not in (owner, bot, 777000, None)
    )


async def forwarded(user, robot, m):
    if m.grouped_id or m.noforwards:
        return None
    peer = await user.get_input_entity("@" + robot.username)
    if getattr(peer, "user_id", None) != robot.id:
        return None

    def key(x):
        h = x.fwd_from
        return (
            x.date,
            x.raw_text,
            type(x.media),
            h.date,
            h.channel_post,
            h.from_id,
            h.from_name,
        )

    for delay in (0, 0.8):
        await asyncio.sleep(delay)
        history = await user.get_messages(peer, limit=20)
        matches = [x for x in history if x.out and x.fwd_from and key(x) == key(m)]
        if matches:
            if len(matches) != 1 or matches[0].noforwards or matches[0].grouped_id:
                return None
            return dict(text="", forward=matches[0].id, preview=m.id, source=robot.id)
    return None


async def deliver(client, p, item):
    if item.get("forward"):
        if await client.is_bot():
            peer, mid = p, item["preview"]
        else:
            peer = await client.get_input_entity(item["source"])
            mid = item["forward"]
            msg = await client.get_messages(peer, ids=mid)
            if not (
                msg
                and msg.chat_id == item["source"]
                and msg.out
                and msg.fwd_from
                and not msg.noforwards
            ):
                raise ValueError("Forward source unavailable")
        if not await client.forward_messages(p, mid, from_peer=peer):
            raise ValueError("Forward failed")
        return
    if item.get("file"):
        path = DATA / item["file"]
        if not path.resolve().is_relative_to(DATA.resolve()):
            raise ValueError()
        await client.send_file(
            p,
            str(path),
            caption=item["text"],
            parse_mode=None,
            force_document=item["doc"],
        )
    else:
        await client.send_message(p, item["text"], parse_mode=None, link_preview=False)


async def template(e):
    m = e.message
    item = {"text": m.raw_text or ""}
    if m.grouped_id or m.voice or m.sticker or m.video_note:
        raise ValueError("Send one message at a time")
    if m.document or isinstance(m.media, types.MessageMediaPhoto):
        if m.file.size and m.file.size > 50 * 1024**2:
            raise ValueError("Pick a file up to 50 MB")
        folder = DATA / uuid.uuid4().hex
        folder.mkdir()
        name = Path(m.file.name or ("file" + (m.file.ext or ".bin"))).name
        if name in ("", ".", ".."):
            name = "file.bin"
        saved = await m.download_media(file=str(folder / name))
        if not saved:
            raise ValueError("Could not download that file")
        item.update(file=str(Path(saved).relative_to(DATA)), doc=bool(m.document))
    elif not item["text"].strip() or (m.media and not m.web_preview):
        raise ValueError("Send a message or attach a photo or file")
    return item


class ReadNotConfirmed(Exception):
    pass


async def verify_read(user, p):
    from telethon import functions as fn

    peer = await user.get_input_entity(p)

    async def dialog():
        result = await user(
            fn.messages.GetPeerDialogsRequest(peers=[types.InputDialogPeer(peer)])
        )
        if not result.dialogs or getattr(result.dialogs[0].peer, "user_id", None) != p:
            raise ReadNotConfirmed()
        return result.dialogs[0]

    d = await dialog()
    for attempt in range(3):
        if d.unread_count == 0:
            return
        if d.top_message <= 0:
            raise ReadNotConfirmed()
        await user(fn.messages.ReadHistoryRequest(peer=peer, max_id=d.top_message))
        await asyncio.sleep(0.35)
        d = await dialog()
        if d.unread_count == 0:
            print("READ VERIFIED")
            return
    raise ReadNotConfirmed()


async def run():
    setup = sys.argv[1:] == ["setup"]
    if setup:
        api = int(input("API ID  "))
        key = getpass.getpass("API hash  ").strip()
        token = getpass.getpass("BotFather token  ").strip()
        if not re.fullmatch("[a-fA-F0-9]{32}", key) or not re.fullmatch(
            r"\d+:[\w-]+", token
        ):
            sys.exit("Invalid format")
        cfg = dict(api=api, key=key, token=token)
    else:
        cfg = json.loads(CONF.read_text())

    def client(name):
        return TelegramClient(
            str(DATA / name),
            cfg["api"],
            cfg["key"],
            flood_sleep_threshold=0,
            request_retries=(3 if setup else 0),
            raise_last_call_error=True,
            connection_retries=4,
            sequential_updates=True,
            device_model="AfterVoice",
        )

    if setup and CONF.exists():
        cfg["session"] = json.loads(CONF.read_text()).get("session", "owner")
    user = client(cfg.get("session", "owner"))
    bot = client("panel" + cfg["token"].split(":")[0])
    try:
        if setup:
            await user.start(
                phone=lambda: input("Owner phone with country code  "),
                code_callback=lambda: getpass.getpass("Telegram login code  "),
                password=lambda: getpass.getpass("Telegram 2FA  "),
            )
            await bot.start(bot_token=cfg["token"])
        else:
            await user.connect()
            await bot.connect()
        me, robot = await user.get_me(), await bot.get_me()
        if (
            not me
            or me.bot
            or not robot
            or not robot.bot
            or robot.id != int(cfg["token"].split(":")[0])
        ):
            sys.exit("The accounts do not match  Run setup again")
        if setup:
            print("Owner ID", me.id, "Panel " + robot.username)
            if input("Type yes to confirm the owner and bot  ").strip() != "yes":
                return
            cfg.update(owner=me.id)
            tmp = CONF.with_suffix(".tmp")
            tmp.write_text(json.dumps(cfg))
            tmp.replace(CONF)
            print("Next step  bash project run")
            return
        if me.id != cfg["owner"]:
            sys.exit("Wrong owner")
        q = Queue(DATA / f"{me.id}.db")
        pending = None
        admin = None
        changing = False

        @user.on(events.NewMessage(outgoing=True))
        async def watch(e):
            if candidate(e, me.id, robot.id) and q.allowed(e.chat_id):
                person = await e.get_chat()
                if (
                    isinstance(person, types.User)
                    and not person.bot
                    and not person.deleted
                ):
                    q.enqueue(person.id, e.id, e.date.timestamp())

        @bot.on(events.NewMessage(incoming=True))
        async def panel(e):
            nonlocal pending, admin
            if changing or not e.is_private or e.sender_id != me.id:
                return
            admin = await e.get_input_sender()

            async def say(t):
                await e.respond(t, buttons=KEYS, parse_mode=None)

            raw = "" if e.message.fwd_from else (e.raw_text or "").strip()
            if e.message.fwd_from and pending not in ("a", "b"):
                return await say("Tap First message or Second message before you forward anything")
            act = ACTIONS.get(raw) if not e.media else None
            if raw in ["/start", "/cancel"] and not e.media:
                act = "status"
            try:
                if act:
                    pending = None
                if act == "swap":
                    if q.get("on"):
                        return await say(
                            "Tap Stop before switching accounts"
                        )
                    q.put("transfer", [uuid.uuid4().hex, time.time() + 86400])
                    return await say(
                        "You have 24 hours to make the switch\nRun this from the project folder\nKeep login codes and passwords out of this chat\nThe new account takes over the panel\nTap Cancel to back out\n\nbash project switch"
                    )
                if act in ("on", "off", "cancel") or raw == "/cancel":
                    q.put("transfer", None)
                if act == "off":
                    q.stop()
                    return await say(
                        "Cleared the queue\nAnything already on its way might still go through"
                    )
                if act == "on":
                    if not all(q.get(k) for k in ("a", "b")):
                        return await say("Set both messages first")
                    q.put("since", int(time.time()))
                    q.put("on", True)
                    return await say(
                        "All set\nBoth messages will go out after each voice note you send in a private chat"
                    )
                if act == "preview":
                    for k in ("a", "b"):
                        if q.get(k):
                            await deliver(bot, admin, q.get(k))
                        else:
                            await say("No message saved yet")
                    return
                if act == "list":
                    ids = q.get("skip", [])
                    if not ids:
                        return await say("No skipped chats yet")
                    for i in range(0, len(ids), 100):
                        await say("\n".join(map(str, ids[i : i + 100])))
                    return
                if act in ("a", "b", "read", "wait", "add", "remove"):
                    pending = act
                    if act in ("a", "b"):
                        return await say(
                            "Type a message or attach a photo or file\nYou can also forward a single message here\nLeave the sender visible and keep the forward in this chat\nIf your message matches a button name type a slash then text then a space before your message"
                        )
                    if act in ("read", "wait"):
                        prompt = (
                            "How long should I wait before marking the chat as read"
                            if act == "read"
                            else "How long should I wait after reading before I send both messages"
                        )
                        return await say(prompt + "\nPick a delay in seconds from 0 to 86400")
                    return await say("Send their user ID or include the at sign before their username")
                if pending:
                    k = pending
                    if k in ("a", "b"):
                        if e.message.fwd_from:
                            item = await forwarded(user, robot, e.message)
                            if not item:
                                return await say(
                                    "That one did not save\nTry forwarding just one message and keep the sender visible"
                                )
                        else:
                            item = await template(e)
                        if not e.media and item["text"].startswith("/text "):
                            item["text"] = item["text"][6:]
                            if not item["text"].strip():
                                raise ValueError()
                        q.put(k, item)
                    elif k in ("read", "wait"):
                        if not raw.isdecimal() or not 0 <= int(raw) <= 86400:
                            raise ValueError()
                        q.put(k, int(raw))
                    else:
                        if raw.startswith("@"):
                            person = await user.get_entity(raw)
                            if not isinstance(person, types.User):
                                raise ValueError()
                            p = person.id
                        elif raw.isdecimal() and 0 < int(raw) < 2**63:
                            p = int(raw)
                        else:
                            raise ValueError()
                        if k == "add":
                            q.stop(p)
                        else:
                            q.put("skip", [x for x in q.get("skip", []) if x != p])
                    pending = None
                    return await say("Saved")
                state = "On" if q.get("on") else "Off"
                counts = dict(q.sql("SELECT stage,count(*) FROM jobs GROUP BY stage"))
                count = sum(counts.get(i, 0) for i in (0, 1, 2, 4))
                await say(
                    f"Account {me.id}  {state}\nRead after {q.get('read', 120)} seconds"
                    f"\nSend {q.get('wait', 30)} seconds after reading"
                    f"\nMessages saved {sum(bool(q.get(k)) for k in ('a', 'b'))} of 2"
                    f"\nWaiting {count}\nNeeds review {counts.get(5, 0)}"
                    f"\nLast error {q.get('error', 'None')}\nPaused for {max(0, int(q.get('pause', 0) - time.time()))} seconds"
                )
            except Exception as exc:
                await say(
                    "Try again or tap Cancel\n"
                    + type(exc).__name__
                )

        async def seen(p):
            await verify_read(user, p)

        async def worker():
            nonlocal changing
            while True:
                try:
                    offer = q.get("offer")
                    if offer:
                        req, target, name = offer
                        if (
                            req
                            and req == q.get("transfer")
                            and req[1] > time.time()
                            and not q.get("on")
                            and target != me.id
                            and re.fullmatch("owner_[a-f0-9]{32}", name)
                            and (DATA / (name + ".session")).is_file()
                        ):
                            tmp = CONF.with_suffix(".tmp")
                            tmp.write_text(
                                json.dumps(dict(cfg, owner=target, session=name))
                            )
                            tmp.replace(CONF)
                            changing = True
                            try:
                                q.put("offer", None)
                                q.put("transfer", None)
                                if not await asyncio.wait_for(user.log_out(), 15):
                                    print("Check Devices in Telegram on your previous account")
                            except Exception:
                                print("Check Devices in Telegram on your previous account")
                            return
                        q.put("offer", None)
                    if not await q.tick(
                        seen, lambda p, item: deliver(user, p, item), before=seen
                    ):
                        await asyncio.sleep(0.35)
                except Exception as err:
                    print("Job error", type(err).__name__)
                    if admin:
                        try:
                            await bot.send_message(
                                admin,
                                "Check the chat and the panel status before trying again\n"
                                + type(err).__name__,
                            )
                        except Exception:
                            pass
                    await asyncio.sleep(1)

        (DATA / "bot.pid").write_text(str(os.getpid()))
        print("Running " + robot.username)
        task = asyncio.create_task(worker())
        try:
            done, _ = await asyncio.wait(
                [task, user.disconnected, bot.disconnected],
                return_when=asyncio.FIRST_COMPLETED,
            )
            for future in done:
                future.result()
            if changing:
                await task
                return True
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
    finally:
        await bot.disconnect()
        await user.disconnect()


async def switch():
    import sqlite3

    cfg = json.loads(CONF.read_text())
    db = sqlite3.connect(DATA / (str(cfg["owner"]) + ".db"), isolation_level=None)

    def get(k):
        row = db.execute("SELECT v FROM config WHERE k=?", (k,)).fetchone()
        return json.loads(row[0]) if row else None

    req = get("transfer")

    def valid():
        return (
            req
            and get("transfer") == req
            and req[1] > time.time()
            and not get("on")
            and not get("offer")
            and json.loads(CONF.read_text()) == cfg
        )

    if not valid():
        sys.exit("Tap Switch account in the bot first")
    phone = getpass.getpass("New phone with country code  ").strip()
    if not re.fullmatch(r"\+[1-9][0-9]{6,14}", phone):
        sys.exit("Invalid phone")
    name = "owner_" + uuid.uuid4().hex
    c = TelegramClient(
        str(DATA / name),
        cfg["api"],
        cfg["key"],
        device_model="AfterVoice",
        flood_sleep_threshold=0,
    )
    sent = False
    try:
        await c.start(
            phone=phone,
            code_callback=lambda: getpass.getpass("Login code  "),
            password=lambda: getpass.getpass("Telegram 2FA  "),
        )
        me = await c.get_me()
        if not me or me.bot or me.id == cfg["owner"]:
            sys.exit("Choose a different personal account")
        print("New owner ID", me.id)
        if (
            input(
                "Type YES to move the panel and sign the app out of the old account  "
            ).strip()
            != "YES"
        ):
            return
        await c.disconnect()
        if not valid():
            sys.exit("Expired or cancelled")
        db.execute(
            "INSERT OR REPLACE INTO config VALUES('offer',?)",
            (json.dumps([req, me.id, name]),),
        )
        sent = True
        for _ in range(60):
            if json.loads(CONF.read_text()).get("session") == name:
                print("Account switched  Wait for restart and tap Start")
                return
            if not get("offer") and json.loads(CONF.read_text()).get("session") != name:
                sent = False
                sys.exit("Cancelled")
            await asyncio.sleep(0.5)
        print("Still waiting  Check the bot status and your Telegram devices")
    finally:
        if not sent:
            try:
                if not c.is_connected():
                    await c.connect()
                if await c.is_user_authorized():
                    await c.log_out()
            except Exception:
                print("Check Devices in Telegram")
        if c.is_connected():
            await c.disconnect()
        db.close()


if __name__ == "__main__":
    if sys.argv[1:] == ["switch"]:
        os.umask(0o077)
        guard = open(DATA / "switch.lock", "a")
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        asyncio.run(switch())
        sys.exit(0)

    os.umask(0o077)
    DATA.mkdir(mode=0o700, exist_ok=True)
    lock = open(DATA / "lock", "a")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        sys.exit("Already running")
    logging.basicConfig(level=logging.CRITICAL)
    try:
        while asyncio.run(run()):
            print("Restarting panel")
    except KeyboardInterrupt:
        pass
    except Exception as err:
        sys.exit("Startup error  " + type(err).__name__)
