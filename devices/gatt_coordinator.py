"""GATT Query Coordinator — manages BLE GATT connections across all adapters.

Ensures only one GATT connection is active at a time and pauses the
shared BLE scanner during connections to avoid HCI contention.

Used by LiTime batteries and Govee sensors — any adapter that needs
active GATT polling instead of passive BLE advertisement listening.
"""

import asyncio
from typing import Callable, Optional


class GATTQueryCoordinator:
    """Serializes GATT queries across multiple adapters, pausing the
    BLE scanner during each connection to avoid HCI contention."""

    def __init__(self, poll_interval: int = 30):
        self._queue: asyncio.Queue = asyncio.Queue()
        self._poll_interval = poll_interval
        self._task: Optional[asyncio.Task] = None
        self._scanner = None  # set by server.py lifespan

    def set_scanner(self, scanner):
        """Set the shared BLE scanner instance."""
        self._scanner = scanner

    async def query(self, name: str, query_fn: Callable) -> dict:
        """Submit a GATT query. Returns the parsed result or None."""
        result_future = asyncio.get_event_loop().create_future()
        await self._queue.put((name, query_fn, result_future))
        return await result_future

    async def start(self):
        """Start the coordinator background task."""
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._run_loop())

    async def stop(self):
        """Stop the coordinator and resume the scanner."""
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        # Resume scanner if it was paused
        if self._scanner:
            try:
                await self._scanner.start()
            except Exception as e:
                print(f"[GATT] Failed to restart scanner: {e}", flush=True)

    async def _run_loop(self):
        """Process queries from the queue, one at a time."""
        print("[GATT] Coordinator started", flush=True)
        await asyncio.sleep(5)  # wait for startup to settle

        while True:
            try:
                # Get next query (blocks until available)
                name, query_fn, result_future = await asyncio.wait_for(
                    self._queue.get(), timeout=60
                )

                # Pause BLE scanner during GATT connection
                if self._scanner:
                    try:
                        await self._scanner.stop()
                        await asyncio.sleep(1)  # let scanner fully stop
                    except Exception as e:
                        print(f"[GATT] Scanner stop warning: {e}", flush=True)

                # Run the query
                try:
                    result = await query_fn()
                    result_future.set_result(result)
                    if result:
                        status = ", ".join(f"{k}={v}" for k, v in list(result.items())[:3])
                        print(f"[GATT] ✅ {name}: {status}", flush=True)
                    else:
                        print(f"[GATT] ❌ {name}: no data", flush=True)
                except Exception as e:
                    result_future.set_result(None)
                    print(f"[GATT] ❌ {name}: {e}", flush=True)

                # Resume BLE scanner
                if self._scanner:
                    try:
                        await self._scanner.start()
                    except Exception as e:
                        print(f"[GATT] Scanner start warning: {e}", flush=True)

                # Small delay between queries to let scanner stabilize
                await asyncio.sleep(1)

            except asyncio.TimeoutError:
                # No queries pending — check scanner is running
                if self._scanner:
                    try:
                        await self._scanner.start()
                    except Exception as e:
                        print(f"[GATT] Scanner restart warning: {e}", flush=True)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                print(f"[GATT] Coordinator error: {e}", flush=True)
                await asyncio.sleep(5)


# Singleton instance
coordinator = GATTQueryCoordinator()
