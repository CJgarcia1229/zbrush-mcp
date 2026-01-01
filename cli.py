"""Run the same MCP definitions locally in a client with a stale tool list."""

import argparse
import asyncio
import base64
import json
import sys

from server import mcp


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tool", nargs="?", default="list")
    parser.add_argument("arguments", nargs="?", default="{}")
    args = parser.parse_args()
    if args.tool == "list":
        for tool in await mcp.list_tools():
            print(tool.name, tool.description)
        return
    if args.tool == "schema":
        tool = next(t for t in await mcp.list_tools() if t.name == args.arguments)
        print(json.dumps(tool.inputSchema, indent=2))
        return
    if args.tool == "viewport" and sys.stdout.isatty():
        parser.error("Redirect JPEG output to a private file.")
    for item in await mcp.call_tool(args.tool, json.loads(args.arguments)):
        if item.type == "image":
            sys.stdout.buffer.write(base64.b64decode(item.data))
        else:
            print(item.text)


if __name__ == "__main__":
    asyncio.run(main())
