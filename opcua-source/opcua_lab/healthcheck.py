import asyncio
import os
from asyncua import Client, ua


async def main():
    async with Client(os.getenv("HEALTH_ENDPOINT", "opc.tcp://127.0.0.1:4840/zebline/"), timeout=3) as client:
        await client.get_node(ua.ObjectIds.Server_ServerStatus_CurrentTime).read_value()


if __name__ == "__main__":
    asyncio.run(main())
