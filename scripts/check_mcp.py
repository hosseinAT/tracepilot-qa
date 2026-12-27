"""Connect through MCP stdio, read a case, run the agent pipeline and check access."""

import asyncio
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    allowed = ["TRACE_DB", "TRACE_ENCODER", "LD_LIBRARY_PATH", "OPENBLAS_NUM_THREADS"]
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "tracepilot", "mcp"],
        env={k: os.environ[k] for k in allowed if k in os.environ},
    )
    async with stdio_client(params) as (read, write), ClientSession(read, write) as client:
        await client.initialize()
        tools = await client.list_tools()
        assert {t.name for t in tools.tools} == {"read_case", "search_evidence", "investigate_failure"}
        for name, arg in [
            ("read_case", {"incident": "CAM-104"}),
            ("search_evidence", {"question": "CAM-104"}),
            ("investigate_failure", {"question": "Welcher Test betrifft CAM-104?"}),
        ]:
            r = await client.call_tool(name, arg)
            assert not r.isError and "CAM-104" in str(r.content) and "ticket:" not in str(r.content)
        assert (await client.call_tool("read_case", {"incident": "invalid"})).isError
    print("MCP passed all three tools and rejected invalid input")


if __name__ == "__main__":
    asyncio.run(main())
