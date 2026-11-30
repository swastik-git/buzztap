import asyncio

from buzztap.telegram_bot.publish_flow import PUBLISH_CRASHED, PublishFlow


class FakePublisher:
    def __init__(self, error=None):
        self.error = error

    async def publish_instagram(self, draft_id):
        if self.error:
            raise self.error
        return f"posted {draft_id}"

    async def posted_on_x(self, draft_id):
        return f"x {draft_id}"


class FakeSender:
    def __init__(self):
        self.messages = []

    async def send_message(self, chat_id, text, *, silent=False):
        self.messages.append((chat_id, text))
        return True


def test_results_are_reported():
    sender = FakeSender()
    flow = PublishFlow(FakePublisher(), sender, "42")
    asyncio.run(flow.approve(1))
    asyncio.run(flow.posted_on_x(2))
    assert sender.messages == [("42", "posted 1"), ("42", "x 2")]


def test_a_crash_is_reported():
    sender = FakeSender()
    asyncio.run(PublishFlow(FakePublisher(RuntimeError("boom")), sender, "42").approve(1))
    assert sender.messages == [("42", PUBLISH_CRASHED)]
