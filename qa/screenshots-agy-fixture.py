"""Fake only the Antigravity CLI responses used by the native screenshot fixture."""

import json
import os
from pathlib import Path
import sys
import time


def main():
    fixture = Path(os.environ["PHA_NGU_AGY_FIXTURE"])
    mode = fixture.read_text().strip()
    args = sys.argv[1:]
    if args == ["logout"]:
        fixture.write_text("login_waiting" if mode == "reauth_cancel" else "login_required")
        return 0
    if args == ["login"]:
        if mode == "login_waiting":
            fixture.write_text("login_required")
            time.sleep(60)
        fixture.write_text("ready")
        return 0
    if args == ["login", "--status"]:
        if mode == "slow":
            time.sleep(60)
        if mode in ("login_required", "session_expired", "reauth_cancel"):
            print("Not signed in" if mode == "login_required" else "invalid_grant", file=sys.stderr)
            return 1
        return 0
    if args == ["models"]:
        print("gemini-helium-low\tGemini Helium (Low)")
        if mode != "model_error":
            print("gemini-helium-high\tGemini Helium (High)")
            print("gemini-helium-medium\tGemini Helium (Medium)")
        return 0
    if args == ["usage"]:
        remaining = 0 if mode == "quota_exhausted" else 82
        print(f"Gemini Models\tFive Hour Limit Remaining\t{remaining}%")
        return 0
    for line in sys.stdin:
        if line.strip():
            result = {"status": "SUCCESS", "response": "OK"}
            if mode == "quota_exhausted":
                result = {"status": "ERROR", "error": "RESOURCE_EXHAUSTED"}
            print(json.dumps({"event": "result", "result": result}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
