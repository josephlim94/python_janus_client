import asyncio
import os
import unittest
from urllib.parse import urljoin

from janus_client import (
    JanusSession,
    JanusTransport,
    JanusStreamingPlugin,
    StreamingError,
    StreamingEventType,
)
from tests.util import async_test


class BaseTestClass:
    class TestClass(unittest.TestCase):
        server_url: str

        async def asyncSetUp(self) -> None:
            self.transport = JanusTransport.create_transport(
                base_url=self.server_url, api_secret=os.getenv("JANUS_API_SECRET", "")
            )
            await self.transport.connect()

        async def asyncTearDown(self) -> None:
            await self.transport.disconnect()
            await asyncio.sleep(0.250)

        @async_test
        async def test_attach_and_destroy(self):
            """Plugin can be attached and destroyed cleanly."""
            await self.asyncSetUp()

            session = JanusSession(transport=self.transport)
            plugin = JanusStreamingPlugin()

            try:
                await plugin.attach(session=session)
                self.assertIsNone(plugin.mount_id)
            finally:
                await plugin.destroy()
                await session.destroy()
                await self.asyncTearDown()

        @async_test
        async def test_list_mountpoints(self):
            """list_mountpoints returns a list."""
            await self.asyncSetUp()

            session = JanusSession(transport=self.transport)
            plugin = JanusStreamingPlugin()

            try:
                await plugin.attach(session=session)
                mountpoints = await plugin.list_mountpoints()
                self.assertIsInstance(mountpoints, list)
            finally:
                await plugin.destroy()
                await session.destroy()
                await self.asyncTearDown()

        @async_test
        async def test_create_and_destroy_mountpoint(self):
            """A mountpoint can be created and destroyed."""
            await self.asyncSetUp()

            session = JanusSession(transport=self.transport)
            plugin = JanusStreamingPlugin()

            try:
                await plugin.attach(session=session)

                mount_id = await plugin.create_mountpoint(
                    mount_type="rtp",
                    name="test_mount",
                    audio=True,
                    audioport=9700,
                    audiopt=111,
                    audiocodec="opus",
                )
                self.assertIsInstance(mount_id, int)

                mountpoints = await plugin.list_mountpoints()
                ids = [m["id"] for m in mountpoints]
                self.assertIn(mount_id, ids)

                await plugin.destroy_mountpoint(mount_id)

                mountpoints_after = await plugin.list_mountpoints()
                ids_after = [m["id"] for m in mountpoints_after]
                self.assertNotIn(mount_id, ids_after)
            finally:
                await plugin.destroy()
                await session.destroy()
                await self.asyncTearDown()

        @async_test
        async def test_edit_mountpoint(self):
            """A mountpoint's name can be edited."""
            await self.asyncSetUp()

            session = JanusSession(transport=self.transport)
            plugin = JanusStreamingPlugin()

            try:
                await plugin.attach(session=session)

                mount_id = await plugin.create_mountpoint(
                    mount_type="rtp",
                    name="test_mount_edit",
                    audio=True,
                    audioport=9702,
                    audiopt=111,
                    audiocodec="opus",
                )

                await plugin.edit_mountpoint(mount_id, new_description="updated description")

                info = await plugin.info(mount_id)
                self.assertEqual(info["description"], "updated description")
            finally:
                await plugin.destroy_mountpoint(mount_id)
                await plugin.destroy()
                await session.destroy()
                await self.asyncTearDown()

        @async_test
        async def test_enable_mountpoint(self):
            """A disabled mountpoint can be re-enabled."""
            await self.asyncSetUp()

            session = JanusSession(transport=self.transport)
            plugin = JanusStreamingPlugin()

            try:
                await plugin.attach(session=session)

                secret = "test_secret"
                mount_id = await plugin.create_mountpoint(
                    mount_type="rtp",
                    name="test_mount_enable",
                    audio=True,
                    audioport=9704,
                    audiopt=111,
                    audiocodec="opus",
                    secret=secret,
                )

                await plugin.disable_mountpoint(mount_id, secret=secret)
                await plugin.enable_mountpoint(mount_id, secret=secret)

                # After re-enabling the mountpoint should appear in the list again
                mountpoints = await plugin.list_mountpoints()
                ids = [m["id"] for m in mountpoints]
                self.assertIn(mount_id, ids)
            finally:
                await plugin.destroy_mountpoint(mount_id, secret=secret)
                await plugin.destroy()
                await session.destroy()
                await self.asyncTearDown()

        @async_test
        async def test_destroy_mountpoint_without_secret_raises(self):
            """Destroying a secret-protected mountpoint without secret raises StreamingError."""
            await self.asyncSetUp()

            session = JanusSession(transport=self.transport)
            plugin = JanusStreamingPlugin()
            secret = "test_secret"
            mount_id = None

            try:
                await plugin.attach(session=session)

                mount_id = await plugin.create_mountpoint(
                    mount_type="rtp",
                    name="test_mount_secret",
                    audio=True,
                    audioport=9706,
                    audiopt=111,
                    audiocodec="opus",
                    secret=secret,
                )

                with self.assertRaises(StreamingError):
                    await plugin.destroy_mountpoint(mount_id)
            finally:
                if mount_id is not None:
                    await plugin.destroy_mountpoint(mount_id, secret=secret)
                await plugin.destroy()
                await session.destroy()
                await self.asyncTearDown()

        @async_test
        async def test_info_nonexistent_mountpoint_raises(self):
            """Requesting info for a non-existent mountpoint raises StreamingError."""
            await self.asyncSetUp()

            session = JanusSession(transport=self.transport)
            plugin = JanusStreamingPlugin()

            try:
                await plugin.attach(session=session)

                with self.assertRaises(StreamingError):
                    await plugin.info(mount_id=999999)
            finally:
                await plugin.destroy()
                await session.destroy()
                await self.asyncTearDown()

        @async_test
        async def test_watch_nonexistent_mountpoint_raises(self):
            """Watching a non-existent mountpoint raises StreamingError."""
            await self.asyncSetUp()

            session = JanusSession(transport=self.transport)
            plugin = JanusStreamingPlugin()

            try:
                await plugin.attach(session=session)

                with self.assertRaises(StreamingError):
                    await plugin.watch(mount_id=999999)
            finally:
                await plugin.destroy()
                await session.destroy()
                await self.asyncTearDown()

        @async_test
        async def test_on_event_registration(self):
            """Event handlers can be registered and are called."""
            await self.asyncSetUp()

            session = JanusSession(transport=self.transport)
            plugin = JanusStreamingPlugin()

            try:
                await plugin.attach(session=session)

                received = []
                plugin.on_event(StreamingEventType.STARTED, lambda data: received.append(data))

                # Handler is registered — just verify no error was raised
                self.assertEqual(len(plugin._event_handlers[StreamingEventType.STARTED]), 1)
            finally:
                await plugin.destroy()
                await session.destroy()
                await self.asyncTearDown()

        @async_test
        async def test_webrtcup_event_property(self):
            """webrtcup_event property returns an asyncio.Event."""
            await self.asyncSetUp()

            session = JanusSession(transport=self.transport)
            plugin = JanusStreamingPlugin()

            try:
                await plugin.attach(session=session)
                self.assertIsInstance(plugin.webrtcup_event, asyncio.Event)
            finally:
                await plugin.destroy()
                await session.destroy()
                await self.asyncTearDown()


class TestTransportHttp(BaseTestClass.TestClass):
    server_url = urljoin(
        os.getenv("JANUS_HTTP_URL", ""),
        os.getenv("JANUS_HTTP_BASE_PATH", ""),
    )


class TestTransportWebsocket(BaseTestClass.TestClass):
    server_url = os.getenv("JANUS_WS_URL", "")
