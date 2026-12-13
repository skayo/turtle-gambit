import asyncio
import logging
import signal

from aiohttp import web

from server import config
from server.fleet import Fleet
from server.jobs import Jobs
from server.local import local_app
from server.map import Map
from server.public import public_app
from server.store import Store

log = logging.getLogger(__name__)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    asyncio.run(serve(config.load()))


async def serve(settings: config.Config) -> None:
    stopped = asyncio.Event()
    for number in (signal.SIGINT, signal.SIGTERM):
        asyncio.get_running_loop().add_signal_handler(number, stopped.set)

    database = config.home() / "turtles.db"
    store, map = Store(database), Map(database)
    fleet, jobs = Fleet(store, map, settings.never_dig, settings.dig_in_chunks), Jobs(store, map)
    public = web.AppRunner(public_app(fleet, settings), access_log=None)
    local = web.AppRunner(local_app(fleet, jobs), access_log=None)
    try:
        # A second control server fails here, before it could take over the first one's socket file.
        await public.setup()
        await web.TCPSite(public, "127.0.0.1", settings.port).start()
        await local.setup()
        await web.UnixSite(local, str(config.socket_path())).start()
        log.info("listening on port %d", settings.port)
        await stopped.wait()
    finally:
        jobs.close()
        for turtle in fleet:
            turtle.hang_up()
        await local.cleanup()
        await public.cleanup()
