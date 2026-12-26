"""Starts the simulated Extend examples: uv run python extend-examples/run.py"""
import os
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "src")]


def write_designs() -> None:
    from simulator.design import ROOT, load, markdown
    for folder in sorted(ROOT.glob("[0-9][0-9]-*")):
        (folder / "DESIGN.md").write_text(markdown(load(folder)))


def main() -> None:
    import httpx
    import uvicorn

    port, mock_port = int(os.environ.get("EXTEND_PORT", 8090)), int(os.environ.get("EXTEND_MOCK_PORT", 8091))
    os.environ["WORKDAY_BASE_URL"] = f"http://127.0.0.1:{mock_port}"
    mock = uvicorn.Server(uvicorn.Config("mock_workday.server:app", host="127.0.0.1", port=mock_port, log_level="warning"))
    threading.Thread(target=mock.run, daemon=True).start()
    for _ in range(100):
        try:
            httpx.get(f"http://127.0.0.1:{mock_port}/health", timeout=1)
            break
        except httpx.HTTPError:
            time.sleep(0.1)
    else:
        raise SystemExit("The mock tenant didn't start.")
    print(f"\n  Extend examples (simulated): http://127.0.0.1:{port}\n")
    uvicorn.run("simulator.server:app", host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    write_designs() if "--write-designs" in sys.argv else main()
