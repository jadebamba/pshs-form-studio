"""Entry point for the Windows build: start the engine and open the browser."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import server  # noqa: E402


def main() -> int:
    port = int(os.environ.get("PSHS_PORT", "8765"))
    try:
        httpd = server.serve(port=port)
    except OSError:
        # that port is taken — let the system pick one instead of failing
        httpd = server.serve(port=0)
    port = httpd.server_port
    print(f"  PSHS Form Studio is running at http://127.0.0.1:{port}/", flush=True)
    print("  Close this window when you are done.\n", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
