"""A virtual clock for exploring the gap between a read and a reply"""

from dataclasses import dataclass, field
from heapq import heappop, heappush


@dataclass(order=True, frozen=True)
class Event:
    second: int
    order: int
    chat: str
    kind: str
    messages: tuple[str, ...] = ()


@dataclass
class Demo:
    read_delay: int = 120
    send_delay: int = 30
    excluded: set[str] = field(default_factory=set)
    events: list[Event] = field(default_factory=list)
    unread: set[str] = field(default_factory=set)
    seen: set[tuple[str, int]] = field(default_factory=set)

    def voice(self, second, chat, message_id, first, second_message):
        key = chat, message_id
        if key in self.seen or chat in self.excluded:
            return
        self.seen.add(key)
        heappush(self.events, Event(second + self.read_delay, 1, chat,
                                    "read", (first, second_message)))

    def incoming(self, second, chat):
        heappush(self.events, Event(second, 0, chat, "incoming"))

    def run(self, confirm=lambda chat: True):
        while self.events:
            event = heappop(self.events)
            now, chat = event.second, event.chat
            if chat in self.excluded:
                continue
            if event.kind == "incoming":
                self.unread.add(chat)
                yield now, chat, "New message"
                continue
            if chat in self.unread:
                if not confirm(chat):
                    yield now, chat, "Read not confirmed"
                    continue
                self.unread.remove(chat)
                yield now, chat, "Marked as read"
            if event.kind == "read":
                heappush(self.events, Event(now + self.send_delay, 2, chat,
                                            "send", event.messages))
            else:
                for message in event.messages:
                    yield now, chat, message


if __name__ == "__main__":
    demo = Demo()
    demo.voice(0, "Alex", 1, "Sent the project brief", "Forwarded the sample")
    demo.incoming(40, "Alex")
    demo.incoming(145, "Alex")
    for timestamp, name, action in demo.run():
        print(f"{timestamp:3} seconds   {name}   {action}")
