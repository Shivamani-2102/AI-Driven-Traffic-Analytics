import asyncio
from collections import defaultdict
from fastapi import WebSocket


class ConnectionManager:
    """
    WebSocket manager for traffic camera streams.

    Each camera can have multiple connected dashboard clients.

    The AI pipeline normally runs in a background thread, therefore
    broadcast_sync() is used to safely send frames to the FastAPI
    event loop.

    The latest payload is also cached so that a client connecting
    slightly after the pipeline starts immediately receives the
    latest video frame.
    """

    def __init__(self):
        # camera_id -> set of websocket clients
        self.connections = defaultdict(set)

        # websocket -> asyncio event loop
        self.loops = {}

        # camera_id -> latest payload
        self.latest_payload = {}

    # ============================================================
    # CONNECT
    # ============================================================

    async def connect(
        self,
        camera_id: int,
        websocket: WebSocket,
    ):
        """
        Accept and register a dashboard WebSocket client.

        Immediately sends the latest cached frame if one exists.
        """

        await websocket.accept()

        self.connections[camera_id].add(websocket)

        loop = asyncio.get_running_loop()

        self.loops[websocket] = loop

        print(
            f"[WS] Connected | camera={camera_id} "
            f"| clients={len(self.connections[camera_id])}"
        )

        # --------------------------------------------------------
        # IMPORTANT:
        # Send the latest available frame immediately.
        # This prevents the blank-video race condition.
        # --------------------------------------------------------

        latest = self.latest_payload.get(camera_id)

        if latest:
            try:
                await websocket.send_json(latest)

                print(
                    f"[WS] Initial frame sent | camera={camera_id}"
                )

            except Exception as exc:
                print(
                    f"[WS] Initial frame failed | "
                    f"camera={camera_id} | error={exc}"
                )

                self.disconnect(
                    camera_id,
                    websocket,
                )

    # ============================================================
    # DISCONNECT
    # ============================================================

    def disconnect(
        self,
        camera_id: int,
        websocket: WebSocket,
    ):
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

    # ============================================================
    # ASYNC BROADCAST
    # ============================================================

    async def broadcast(
        self,
        camera_id: int,
        payload: dict,
    ):
        """
        Use this when already inside the FastAPI event loop.
        """

        # Always cache latest payload.
        self.latest_payload[camera_id] = payload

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
                    f"[WS] Send failed | "
                    f"camera={camera_id} | "
                    f"error={exc}"
                )

                disconnected.append(
                    websocket
                )

        for websocket in disconnected:

            self.disconnect(
                camera_id,
                websocket,
            )

    # ============================================================
    # THREAD-SAFE BROADCAST
    # ============================================================

    def broadcast_sync(
        self,
        camera_id: int,
        payload: dict,
    ):
        """
        Thread-safe broadcast used by the YOLO pipeline.

        The latest payload is ALWAYS cached, even when no browser
        is currently connected.
        """

        # --------------------------------------------------------
        # Cache latest frame first.
        # --------------------------------------------------------

        self.latest_payload[camera_id] = payload

        clients = list(
            self.connections.get(
                camera_id,
                (),
            )
        )

        if not clients:
            print(
                f"[WS] No clients yet | "
                f"camera={camera_id} | "
                f"latest frame cached"
            )
            return

        for websocket in clients:

            loop = self.loops.get(websocket)

            if loop is None:
                continue

            # ----------------------------------------------------
            # Make sure the event loop is still usable.
            # ----------------------------------------------------

            if loop.is_closed():
                self.disconnect(
                    camera_id,
                    websocket,
                )
                continue

            try:

                future = asyncio.run_coroutine_threadsafe(
                    websocket.send_json(payload),
                    loop,
                )

                # ------------------------------------------------
                # IMPORTANT:
                # We don't block the YOLO thread waiting for the
                # browser to receive every frame.
                # ------------------------------------------------

                def handle_result(
                    completed_future,
                    cam_id=camera_id,
                    ws=websocket,
                ):
                    try:
                        completed_future.result()

                    except Exception as exc:

                        print(
                            f"[WS] Frame send failed | "
                            f"camera={cam_id} | "
                            f"error={exc}"
                        )

                future.add_done_callback(
                    handle_result
                )

            except Exception as exc:

                print(
                    f"[WS] Thread-safe broadcast failed | "
                    f"camera={camera_id} | "
                    f"error={exc}"
                )

    # ============================================================
    # CLIENT COUNT
    # ============================================================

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
    # CLEAR CAMERA
    # ============================================================

    def clear_camera(
        self,
        camera_id: int,
    ):
        """
        Clear cached frame for a camera.
        """

        self.latest_payload.pop(
            camera_id,
            None,
        )


# ================================================================
# GLOBAL CONNECTION MANAGER
# ================================================================

manager = ConnectionManager()


# ================================================================
# BACKWARD-COMPATIBLE ASYNC BROADCAST
# ================================================================

async def broadcast(
    camera_id: int,
    payload: dict,
):
    await manager.broadcast(
        camera_id,
        payload,
    )


# ================================================================
# THREAD-SAFE BROADCAST
# ================================================================

def broadcast_sync(
    camera_id: int,
    payload: dict,
):
    manager.broadcast_sync(
        camera_id,
        payload,
    )