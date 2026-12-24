"""Limits how many requests are worked on at once; the rest wait at the door.

Every request holds a database connection until its reply is built. If more requests
are let in than there are connections and worker threads, they wait for each other
forever and the whole server stops answering. A short queue in front avoids that.
"""

import asyncio

# GENERAL + PASSWORD must stay below POOL_SIZE + MAX_OVERFLOW.
GENERAL = 20
# Password hashing is slow on purpose, so it has its own small queue.
PASSWORD = 4
PASSWORD_PATHS = ("/auth/login", "/auth/signup")


class LimitInFlight:
    """ASGI middleware.

    A request holds a place only while the app works on it. Its body is read before and
    the reply is sent after, so a slow client cannot hold a place. It also means that a
    save which fails at the last moment is reported as an error, never as a success.
    """

    def __init__(self, app):
        self.app = app
        self.general = asyncio.Semaphore(GENERAL)
        self.password = asyncio.Semaphore(PASSWORD)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"].endswith("/auth/health"):
            return await self.app(scope, receive, send)

        incoming = [await receive()]
        while incoming[-1].get("more_body"):
            incoming.append(await receive())
        if incoming[-1]["type"] == "http.disconnect":
            return
        outgoing = []

        async def next_message():
            return incoming.pop(0) if incoming else await receive()

        async def keep(message):
            outgoing.append(message)

        queue = self.password if scope["path"].endswith(PASSWORD_PATHS) else self.general
        async with queue:
            await self.app(scope, next_message, keep)
        for message in outgoing:
            await send(message)
