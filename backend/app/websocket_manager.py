import asyncio
import logging


logger = logging.getLogger(__name__)


connections = {}


async def connect(
    camera_id,
    websocket,
):

    await websocket.accept()

    camera_id = int(
        camera_id
    )

    connections.setdefault(
        camera_id,
        []
    ).append(
        websocket
    )


async def disconnect(
    camera_id,
    websocket,
):

    camera_id = int(
        camera_id
    )

    if camera_id not in connections:
        return

    connections[
        camera_id
    ] = [

        ws

        for ws in connections[
            camera_id
        ]

        if ws is not websocket

    ]


async def broadcast(
    camera_id,
    payload,
):

    camera_id = int(
        camera_id
    )

    clients = list(
        connections.get(
            camera_id,
            []
        )
    )


    dead = []


    for websocket in clients:

        try:

            await websocket.send_json(
                payload
            )

        except Exception:

            dead.append(
                websocket
            )


    for websocket in dead:

        try:

            connections[
                camera_id
            ].remove(
                websocket
            )

        except ValueError:

            pass


def broadcast_sync(
    camera_id,
    payload,
):

    camera_id = int(
        camera_id
    )

    clients = list(
        connections.get(
            camera_id,
            []
        )
    )


    for websocket in clients:

        try:

            loop = getattr(
                websocket,
                "_traffic_loop",
                None,
            )


            if loop is not None:

                asyncio.run_coroutine_threadsafe(

                    websocket.send_json(
                        payload
                    ),

                    loop,

                )

        except Exception as exc:

            logger.debug(
                "Broadcast error: %s",
                exc,
            )