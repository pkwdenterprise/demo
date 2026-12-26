"""Starts the mock tenant and the portfolio together: python -m portfolio"""
import os
import threading
import time

import httpx
import uvicorn


def main() -> None:
    port, mock_port = int(os.environ.get("PORT", 8080)), int(os.environ.get("MOCK_PORT", 8081))
    if "WORKDAY_BASE_URL" not in os.environ:  # the mock plays both the tenant and the payroll vendor
        os.environ["WORKDAY_BASE_URL"] = f"http://127.0.0.1:{mock_port}"
        os.environ.setdefault("VENDOR_BASE_URL", os.environ["WORKDAY_BASE_URL"])
        os.environ.setdefault("VENDOR_TOKEN", "vendor-demo-token")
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
    print(f"\n  Portfolio: http://127.0.0.1:{port}\n")
    uvicorn.run("portfolio.api:app", host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
