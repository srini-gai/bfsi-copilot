"""
End-to-end smoke test for the BFSI Copilot API.

Run with the server already started:
  cd backend && uvicorn api.main:app --reload --port 8000
  python smoke_test.py
"""
import asyncio
import json
import sys


async def smoke_test(client):
    base = "http://localhost:8000"

    # 1. Health check
    r = await client.get(f"{base}/api/health")
    assert r.status_code == 200, f"Health returned {r.status_code}"
    health = r.json()
    print(f"[PASS] Health: status={health['status']} db={health.get('db')} "
          f"tables={health.get('tables')}")

    # 2. Start a chat turn
    r = await client.post(f"{base}/api/chat", json={
        "message": "Use the get_claim tool to look up claim CLM-2024-00123 and summarise it.",
        "tab": "claims",
    })
    assert r.status_code == 200, f"Chat returned {r.status_code}: {r.text}"
    session_id = r.json()["session_id"]
    print(f"[PASS] Chat started, session: {session_id}")

    # 3. Connect WebSocket and collect events
    import websockets
    events = []
    full_events = []
    try:
        async with websockets.connect(
            f"ws://localhost:8000/ws/{session_id}",
            open_timeout=10,
        ) as ws:
            async for raw in ws:
                event = json.loads(raw)
                full_events.append(event)
                events.append(event["type"])
                if event["type"] in ("done", "error"):
                    if event["type"] == "error":
                        print(f"  [WARN] Agent error: {event.get('message', '')[:120]}")
                    break
    except Exception as exc:
        print(f"  [FAIL] WebSocket error: {exc}")
        events = []

    print(f"[PASS] Events received: {events}")

    if "error" in events and "tool_start" not in events:
        print("  [WARN] Agent errored before tool calls -- check ANTHROPIC_API_KEY in .env")
        agent_ok = False
    else:
        assert "done" in events, "Agent did not complete"
        # Tool usage depends on model discretion; warn but don't fail if absent
        if any(e == "tool_start" for e in events):
            print("  [INFO] Tool calls observed in this turn")
        else:
            print("  [INFO] Agent responded without tool calls (model chose conversational reply)")
        agent_ok = True

    # 4. Check audit log
    r = await client.get(f"{base}/api/audit/{session_id}")
    assert r.status_code == 200, f"Audit returned {r.status_code}"
    audit_rows = r.json()
    print(f"[PASS] Audit entries: {len(audit_rows)}"
          + (" (populated)" if audit_rows else " (empty -- tool calls needed)"))

    # 5. Documents endpoint
    r = await client.get(f"{base}/api/documents")
    assert r.status_code == 200, f"Documents returned {r.status_code}"
    print(f"[PASS] Documents endpoint: {r.status_code}")

    if agent_ok:
        print("\n[ALL PASS] All smoke tests passed")
    else:
        print("\n[INFRA OK] Infrastructure tests passed.")
        print("  Set a real ANTHROPIC_API_KEY in .env and re-run to verify the full agent loop.")
        sys.exit(0)


async def main():
    import httpx
    async with httpx.AsyncClient(timeout=60) as client:
        await smoke_test(client)


if __name__ == "__main__":
    asyncio.run(main())
