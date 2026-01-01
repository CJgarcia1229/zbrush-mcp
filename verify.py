"""Check a real connection without writing to the scene or printing project names."""

import asyncio
import json
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from paths import BASE


async def main():
    params = StdioServerParameters(
        command=sys.executable, args=[str(BASE / "server.py")]
    )
    async with stdio_client(params) as pipes, ClientSession(*pipes) as session:
        await session.initialize()

        async def read(tool):
            reply = await session.call_tool(tool, {})
            if reply.isError:
                raise SystemExit(f"{tool} failed. Check ZBrush and the bridge log.")
            return json.loads(reply.content[0].text)

        print("MCP tools:", len((await session.list_tools()).tools))
        status = await read("status")
        if not status["connected"] or status["pending"]:
            raise SystemExit(
                "Bridge disconnected or busy. Load the plugin and check for dialogs."
            )
        scene = await read("scene")
        rows = (await read("inventory"))["subtools"]
        if (
            len(rows) != scene["count"]
            or not rows
            or rows[scene["index"]]["id"] != scene["id"]
        ):
            raise SystemExit(
                "Open a sculpt and keep selection stable during the check."
            )
        print("Connected. Active selection and inventory agree.")


if __name__ == "__main__":
    asyncio.run(main())
