import asyncio
import logging
from aiohttp import web
from dataclasses import dataclass

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

routes = web.RouteTableDef()

MAX_QUEUE_LENGTH = 1000

@dataclass
class Report:
    content_id: str
    content_type: str
    content: str
    reporter_id: str

def parse_request(body: dict) -> Report:
    required_fields = ["content_id", "content_type", "content", "reporter_id"]
    missing = [f for f in required_fields if f not in body]
    if missing:
        raise web.HTTPBadRequest(reason=f"Missing required fields: {', '.join(missing)}")

    return Report(
        content_id=body["content_id"],
        content_type=body["content_type"],
        content=body["content"],
        reporter_id=body["reporter_id"],
    )

async def process_queue(app: web.Application) -> None:
    while True:
        report = await app["report_queue"].get()
        

@routes.post('/report')
async def report_content(request: web.Request) -> web.Response:
    try:
        body = await request.json()
    except Exception:
        raise web.HTTPBadRequest(reason='Invalid JSON Body')
    
    report = parse_request(body)

    if report.content_id in request.app["seen_content_id"]:
        raise web.HTTPConflict(reason='content_id already exists')
    
    try:
        request.app["seen_content_id"].add(report.content_id)
        request.app["report_queue"].put_nowait(report)
        request.app["saved_reports"][report.content_id] = {
            "content_id": report.content_id,
            "status": "queued",
            "verdict": None,
            "processed_at": None,   
        }
    except asyncio.QueueFull:
        raise web.HTTPServiceUnavailable(reason='Queue is full, cannot process more reports')

    logger.info(f'Received content: {report.content_id}')

    return web.json_response({
        "status": "queued",
        "content_id": report.content_id,
    }, status=201)

@routes.get('/report/{content_id}')
async def get_report(request: web.Request) -> web.Response:
    content_id = request.match_info["content_id"]

    report = request.app["saved_reports"].get(content_id)
    if report is None:
        raise web.HTTPNotFound(reason=f'No report found with content_id: {content_id}')
    
    return web.json_response(report)

async def on_startup(app: web.Application) -> None:
    logger.info("Server starting up")
    app["report_queue"] = asyncio.Queue(maxsize=MAX_QUEUE_LENGTH)
    app["seen_content_id"] = set()
    app["saved_reports"] = {}
    app["worker"] = asyncio.create_task(process_queue(app))

async def on_cleanup(app: web.Application) -> None:
    logger.info("Server shutting down")

def create_app() -> web.Application:
    app = web.Application()
    app.add_routes(routes)
    app.on_startup.append(on_startup)
    app.on_cleanup.append(on_cleanup)
    return app

if __name__ == '__main__':
    app = create_app()
    web.run_app(app, host='127.0.0.1', port=8080)