"""Minimal SMTP server for end-to-end tests: stores every message in a folder, delivers nothing."""
import asyncio
import sys
import time
from pathlib import Path

OUT = Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)


async def handle(reader, writer):
    async def say(line):
        writer.write(line.encode() + b"\r\n")
        await writer.drain()

    to, n = "", 0
    await say("220 sink")
    while line := await reader.readline():
        cmd = line.decode(errors="replace").strip()
        verb = cmd[:4].upper()
        if verb == "RCPT":
            to = cmd.split("<", 1)[-1].split(">")[0]
        if verb == "DATA":
            await say("354 go")
            data = b""
            while (row := await reader.readline()) not in (b".\r\n", b""):
                data += row
            n += 1
            (OUT / f"{time.time_ns()}_{to}.eml").write_bytes(data)
        if verb == "QUIT":
            await say("221 bye")
            break
        await say("250 ok")
    writer.close()


async def main():
    server = await asyncio.start_server(handle, "127.0.0.1", int(sys.argv[1]))
    async with server:
        await server.serve_forever()

asyncio.run(main())
