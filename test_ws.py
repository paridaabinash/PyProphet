import asyncio
import websockets

async def test_logs():
    uri = "ws://localhost:8000/ws/logs"
    try:
        async with websockets.connect(uri) as ws:
            print("Connected to /ws/logs!")
            while True:
                data = await ws.recv()
                print(f"Received: {data}")
    except Exception as e:
        print(f"Connection failed: {e}")

if __name__ == "__main__":
    asyncio.run(test_logs())
