import asyncio
import logging
import signal
import sys

from aiohttp import web

from server import config
from server.feed import Feed
from server.fleet import Fleet
from server.goals import Goals
from server.jobs import Jobs
from server.local import local_app
from server.map import Map
from server.page import page_app
from server.previews import Previews
from server.public import public_app
from server.store import Store

log = logging.getLogger(__name__)

# So long does a thread wait for its turn while another one computes, in seconds. The event loop gives its turn away at
# each row that it reads from the database, and with Python's 5 ms, every turtle would wait along.
TURN = 0.0005


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    sys.setswitchinterval(TURN)
    asyncio.run(serve(config.load()))


async def serve(settings: config.Config) -> None:
    stopped = asyncio.Event()
    for number in (signal.SIGINT, signal.SIGTERM):
        asyncio.get_running_loop().add_signal_handler(number, stopped.set)

    database = config.home() / "turtles.db"
    feed = Feed()
    store, map = Store(database, feed), Map(database, feed)
    fleet, jobs = Fleet(store, map, feed, config.CurrentRules(settings)), Jobs(store, map, feed)
    public = web.AppRunner(public_app(fleet, settings), access_log=None)
    goals = Goals(store, fleet, jobs)
    previews = Previews(fleet, jobs, goals, store, feed)
    local = web.AppRunner(local_app(fleet, jobs, goals, store, previews), access_log=None)
    # A page in a tab that sleeps doesn't hear that it's over, and would hold up the end for a minute.
    page = web.AppRunner(page_app(fleet, jobs, store, feed, previews), access_log=None, shutdown_timeout=1)
    try:
        # A second control server fails here, before it could take over the first one's jobs and socket file.
        await public.setup()
        await web.TCPSite(public, "127.0.0.1", settings.port).start()
        jobs.take_up_unfinished(fleet)
        await local.setup()
        await web.UnixSite(local, str(config.socket_path())).start()
        await page.setup()
        await web.TCPSite(page, "127.0.0.1", settings.page_port).start()
        log.info("listening to turtles on port %d", settings.port)
        log.info("showing them at http://localhost:%d", settings.page_port)
        work = jobs.wait_for_turtles(), goals.hand_out_jobs(), previews.keep_up()
        at_work = [asyncio.create_task(one) for one in work]
        await stopped.wait()
        for task in at_work:
            task.cancel()
    finally:
        jobs.close()
        for turtle in fleet:
            turtle.hang_up()
        await page.cleanup()
        await local.cleanup()
        await public.cleanup()
