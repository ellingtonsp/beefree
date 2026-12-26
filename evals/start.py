"""Starts the ratings receiver detached and writes the login item that would keep it running. Prints no login."""
import json
import os
import plistlib
import shutil
import subprocess
import sys

here = os.path.dirname(os.path.abspath(__file__))
status = json.loads(subprocess.run([shutil.which("tailscale") or sys.exit("Install the tailscale command first."), "status", "--json"], capture_output=True, text=True, check=True).stdout)
owner = status["User"][str(status["Self"]["UserID"])]["LoginName"]
log = os.path.expanduser("~/Library/Logs/freebee-evals.log")
command = [sys.executable, os.path.join(here, "server.py")]
plist = os.path.expanduser("~/Library/LaunchAgents/freebee-evals.plist")
with open(plist, "wb") as f:
    plistlib.dump({
        "Label": "freebee-evals", "ProgramArguments": command, "EnvironmentVariables": {"FREEBEE_EVALS_OWNER": owner},
        "RunAtLoad": True, "KeepAlive": True, "ThrottleInterval": 30, "StandardOutPath": log, "StandardErrorPath": log,
    }, f)
if subprocess.run(["pgrep", "-f", command[1]], capture_output=True).returncode:
    out = open(log, "a")
    subprocess.Popen(command, start_new_session=True, stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                     env={"PATH": "/usr/bin:/bin", "HOME": os.path.expanduser("~"), "FREEBEE_EVALS_OWNER": owner})
    print("started")
else:
    print("already running")
