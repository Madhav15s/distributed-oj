#!/usr/bin/env python3
"""End-to-end check of a running deployment.

Registers a throw-away user, submits programs that must produce each verdict
(in Python, C++ and Java), waits for each verdict over the WebSocket exactly
like the browser does, and checks the stored submission and leaderboard.

    pip install httpx websockets
    python scripts/smoke_test.py --base-url http://localhost:3000
"""

import argparse
import asyncio
import json
import secrets
import sys
import time

import httpx
import websockets

SUM_PROBLEM_SLUG = "sum-two-integers"

PROGRAMS = [
    ("python", "ACCEPTED", "a, b = map(int, input().split())\nprint(a + b)\n"),
    ("cpp", "ACCEPTED", "#include <bits/stdc++.h>\nint main(){long long a,b;std::cin>>a>>b;std::cout<<a+b<<'\\n';}\n"),
    (
        "java",
        "ACCEPTED",
        "import java.util.*;\npublic class Main { public static void main(String[] x) { Scanner s = new Scanner(System.in);"
        " long a = s.nextLong(), b = s.nextLong(); System.out.println(a + b); } }\n",
    ),
    ("python", "WRONG_ANSWER", "print(0)\n"),
    ("cpp", "WRONG_ANSWER", "#include <cstdio>\nint main(){ puts(\"0\"); }\n"),
    ("java", "WRONG_ANSWER", "public class Main { public static void main(String[] x) { System.out.println(0); } }\n"),
    ("python", "CE", "print(\n"),
    ("cpp", "CE", "int main() { return missing; }\n"),
    ("java", "CE", "public class Main { public static void main(String[] x) { int y = ; } }\n"),
    ("python", "RE", "raise SystemExit(3)\n"),
    ("cpp", "RE", "#include <cstdlib>\nint main(){ std::abort(); }\n"),
    ("java", "RE", "public class Main { public static void main(String[] x) { throw new IllegalStateException(\"boom\"); } }\n"),
    ("python", "TLE", "while True:\n    pass\n"),
    ("cpp", "TLE", "int main(){ volatile unsigned long x = 0; for(;;) x++; }\n"),
    ("java", "TLE", "public class Main { public static void main(String[] x) { long i = 0; while (true) { i++; if (i == -1) break; } } }\n"),
    ("python", "MLE", "x = bytearray(900 * 1024 * 1024)\nprint(len(x))\n"),
    ("cpp", "MLE", "#include <vector>\n#include <cstdio>\nint main(){ std::vector<char> v(900u<<20, 1); printf(\"%d\\n\", v[7]); }\n"),
    ("java", "MLE", "public class Main { public static void main(String[] x) { long[] a = new long[400_000_000]; System.out.println(a.length); } }\n"),
    # Heavy but within the limit: must not TLE on a throttled (e.g. 0.1 CPU) host.
    ("python", "ACCEPTED", "for _ in range(12_000_000):\n    pass\na, b = map(int, input().split())\nprint(a + b)\n"),
    # ~99 KB source: larger than the 128 KB-per-variable env limit once base64 encoded.
    ("python", "ACCEPTED", "#" + "x" * 99_000 + "\na, b = map(int, input().split())\nprint(a + b)\n"),
    ("python", "ACCEPTED", "import sys\na, b = map(int, sys.stdin.read().split())\nprint(a + b, end='\\n\\n')  # trailing blank lines are ignored\n"),
]


async def wait_for_verdict(ws_base: str, submission_id: str, timeout: float = 120) -> dict:
    async with websockets.connect(f"{ws_base}/ws/submissions/{submission_id}", open_timeout=20) as socket:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            message = json.loads(await asyncio.wait_for(socket.recv(), timeout=deadline - time.monotonic()))
            if message.get("type") == "verdict":
                return message
    raise TimeoutError(f"no verdict for {submission_id}")


async def submit(client: httpx.AsyncClient, problem_id: str, language: str, source: str) -> httpx.Response:
    """POST a submission, waiting politely when the per-user rate limit is hit."""
    while True:
        response = await client.post("/submissions", json={"problem_id": problem_id, "language": language, "source_code": source})
        if response.status_code != 429:
            return response.raise_for_status()
        print("      rate limited; waiting 15s")
        await asyncio.sleep(15)


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:3000")
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    ws_base = base.replace("https://", "wss://").replace("http://", "ws://")
    failures = 0

    async with httpx.AsyncClient(base_url=f"{base}/api", timeout=60, follow_redirects=True) as client:
        name = f"smoke_{secrets.token_hex(4)}"
        password = secrets.token_urlsafe(12)
        response = await client.post("/auth/register", json={"username": name, "email": f"{name}@example.com", "password": password})
        response.raise_for_status()
        token = (await client.post("/auth/login", data={"username": name, "password": password})).raise_for_status().json()["access_token"]
        client.headers["Authorization"] = f"Bearer {token}"

        problem = (await client.get(f"/problems/{SUM_PROBLEM_SLUG}")).raise_for_status().json()
        hidden = [case for case in problem["test_cases"] if not case["is_sample"]]
        print(f"problem {problem['title']!r}: {len(problem['test_cases'])} visible test cases (hidden leaked: {bool(hidden)})")
        if hidden:
            failures += 1

        for language, expected, source in PROGRAMS:
            started = time.monotonic()
            queued = await submit(client, problem["id"], language, source)
            submission_id = queued.json()["submission_id"]
            verdict = await wait_for_verdict(ws_base, submission_id)
            stored = (await client.get(f"/submissions/{submission_id}")).raise_for_status().json()
            ok = verdict["verdict"] == expected == stored["verdict"]
            failures += not ok
            print(
                f"{'PASS' if ok else 'FAIL'} {language:6} expected {expected:12} got {verdict['verdict']:12}"
                f" time={verdict.get('runtime_ms')}ms mem={verdict.get('memory_used_mb')}MB"
                f" worker={verdict.get('worker_id')} ({time.monotonic() - started:.1f}s end-to-end)"
            )
            if not ok:
                print("     ", (verdict.get("error_message") or "")[:300].replace("\n", "\n      "))

        # A verdict that finished before the socket connected must still arrive.
        queued = (await submit(client, problem["id"], "python", "print(sum(map(int, input().split())))\n")).json()
        await asyncio.sleep(8)
        late = await wait_for_verdict(ws_base, queued["submission_id"], timeout=20)
        ok = late["verdict"] == "ACCEPTED"
        failures += not ok
        print(f"{'PASS' if ok else 'FAIL'} late WebSocket subscriber receives stored verdict ({late['verdict']})")

        board = (await client.get("/leaderboard")).raise_for_status().json()
        mine = next((row for row in board if row["username"] == name), None)
        ok = mine is not None and mine["accepted_count"] == 1
        failures += not ok
        print(f"{'PASS' if ok else 'FAIL'} leaderboard lists {name} with 1 solved problem")

    async with httpx.AsyncClient(timeout=20) as plain:
        response = await plain.get(f"{base}/health")
        # Behind nginx (docker compose) /health is the SPA; the API itself serves it.
        if response.headers.get("content-type", "").startswith("application/json"):
            print(f"health: {response.json()}")
    print("ALL PASSED" if failures == 0 else f"{failures} FAILED")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
