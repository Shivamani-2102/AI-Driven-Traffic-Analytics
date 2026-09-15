import asyncio
from collections import defaultdict

from fastapi import WebSocket


class ConnectionManager:
    """
    Manages WebSocket connections for each traffic camera.

    Each camera can have multiple dashboard clients connected.
    The AI pipeline may run in a background thread, so
    broadcast_sync() is provided for thread-safe broadcasting.
    """

    def __init__(self):
        # camera_id -> set of WebSocket connections
        self.connections = defaultdict(set)

        # websocket -> asyncio event loop
        self.loops = {}

    # ========================================================
    # CONNECT
    # ========================================================

    async def connect(
        self,
        camera_id: int,
        websocket: WebSocket,
    ):
        """
        Accept and register a WebSocket client.
        """

        await websocket.accept()

        self.connections[camera_id].add(websocket)

        # Store the event loop associated with this connection.
        self.loops[websocket] = asyncio.get_running_loop()

        print(
            f"[WS] Connected | camera={camera_id} "
            f"| clients={len(self.connections[camera_id])}"
        )

    # ========================================================
    # DISCONNECT
    # ========================================================

    def disconnect(
        self,
        camera_id: int,
        websocket: WebSocket,
    ):
        """
        Remove a WebSocket client.
        """

        clients = self.connections.get(camera_id)

        if clients:

            clients.discard(websocket)

            if not clients:
                self.connections.pop(
                    camera_id,
                    None,
                )

        self.loops.pop(
            websocket,
            None,
        )

        print(
            f"[WS] Disconnected | camera={camera_id}"
        )

    # ========================================================
    # ASYNC BROADCAST
    # ========================================================

    async def broadcast(
        self,
        camera_id: int,
        payload: dict,
    ):
        """
        Broadcast JSON payload to all clients connected
        to a particular camera.

        Use this when already inside an asyncio event loop.
        """

        clients = list(
            self.connections.get(
                camera_id,
                (),
            )
        )

        if not clients:
            return

        disconnected = []

        for websocket in clients:

            try:

                await websocket.send_json(
                    payload
                )

            except Exception as exc:

                print(
                    f"[WS] Send failed | camera={camera_id} "
                    f"| error={exc}"
                )

                disconnected.append(
                    websocket
                )

        # Remove broken connections
        for websocket in disconnected:

            self.disconnect(
                camera_id,
                websocket,
            )

    # ========================================================
    # THREAD-SAFE BROADCAST
    # ========================================================

    def broadcast_sync(
        self,
        camera_id: int,
        payload: dict,
    ):
        """
        Thread-safe WebSocket broadcast.

        IMPORTANT:
        The YOLO video-processing pipeline runs in a
        background thread. It cannot directly await
        manager.broadcast().

        This method schedules the async broadcast on
        each WebSocket client's event loop.
        """

        clients = list(
            self.connections.get(
                camera_id,
                (),
            )
        )

        if not clients:
            return

        for websocket in clients:

            loop = self.loops.get(
                websocket
            )

            if loop is None:
                continue

            try:

                asyncio.run_coroutine_threadsafe(
                    websocket.send_json(payload),
                    loop,
                )

            except Exception as exc:

                print(
                    f"[WS] Thread-safe broadcast failed "
                    f"| camera={camera_id} "
                    f"| error={exc}"
                )

    # ========================================================
    # CLIENT COUNT
    # ========================================================

    def client_count(
        self,
        camera_id: int,
    ) -> int:

        return len(
            self.connections.get(
                camera_id,
                (),
            )
        )


# ============================================================
# GLOBAL CONNECTION MANAGER
# ============================================================

manager = ConnectionManager()


# ============================================================
# BACKWARD-COMPATIBLE BROADCAST FUNCTION
# ============================================================

async def broadcast(
    camera_id: int,
    payload: dict,
):
    """
    Existing async broadcast helper.

    Kept for compatibility with existing project code.
    """

    await manager.broadcast(
        camera_id,
        payload,
    )


def broadcast_sync(
    camera_id: int,
    payload: dict,
):
    """
    Synchronous helper for the AI pipeline.

    The pipeline can simply call:

        broadcast_sync(camera_id, payload)
    """

    manager.broadcast_sync(
        camera_id,
        payload,
    )