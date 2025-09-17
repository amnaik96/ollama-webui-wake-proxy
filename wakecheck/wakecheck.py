import os
import time
import socket
import logging
from flask import Flask, jsonify, request
import requests
import threading
from wakeonlan import send_magic_packet

# Initialize logging, the Flask app, and (global) variables before the script is run.
# --- Configure logging ---
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)

logger = logging.getLogger(__name__)

app = Flask(__name__)
lock = threading.Lock()

#region Environment Variables from docker compose to control app parameters
# alternate values are defaults
# Mandatory
REMOTE_IP = os.getenv("REMOTE_IP", "192.168.50.100")
REMOTE_PORT = int(os.getenv("REMOTE_PORT", "11434"))
MAC_ADDRESS = os.getenv("MAC_ADDRESS", "E0:D5:5E:2A:49:1A")
# wakecheck will optionally ignore the first request initiated by Open WebUI on page refreshes after a certain cooldown
# This can avoid spurious wakeups that waste power. 
INIT_COOLDOWN = int(os.getenv("INIT_COOLDOWN", 0))
CHECK_INTERVAL = float(os.getenv("CHECK_INTERVAL", "2"))  # interval before trying again.
#endregion

# logs what Open WebUI is trying to send ollama

def is_port_open(host, port, timeout=CHECK_INTERVAL) -> bool:
    """Return True if TCP port is open, else False."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False

# def check_ignore_conditions(orig_method, orig_uri) -> str:
#     '''Checks if timeout conditions are met to ignore wake calls'''
#     # First call on loading Open WebUI is method:
#     if "/api/version" in orig_uri:

def check_ignore_conditions(INIT_COOLDOWN: int) -> bool:
    """Check whether this GET: /api/version or /api/tags request should be skipped.
    Goal is to block the FIRST /version or /tags request after <init_cooldown> seconds."""
    now = time.time()
    # 
    PLACEHOLDER = "/tmp/version_check.txt"
    with lock:
        if os.path.exists(PLACEHOLDER):
            mtime = os.path.getmtime(PLACEHOLDER)
            age = now - mtime

            if age < INIT_COOLDOWN:
                # GET was requested before the INIT_COOLDOWN time passed, so let it through.
                return True
            else:
                # Cooldown is up. Reset the file modified time to the current time so the next request goes through.
                os.utime(PLACEHOLDER, None)
                return False
        else:
            # Create the file if it doesn't exist, but skip this first request.
            with open(PLACEHOLDER, "w") as f:
                f.write(f"Created: {str(now)}")
            return False



@app.route("/wakecheck")  # flask decorator -- shorthand for some boilerplate
def wakecheck():
    # This logs what Open WebUI is trying to send ollama
    # nginx.confg passes "request_method" and "request_uri" directly through to here.
    orig_method = request.headers.get("X-Orig-Method")
    orig_uri = request.headers.get("X-Orig-Uri")

    # OPEN WEBUI BEHAVIOR:
    # Every time the page is refreshed: GET /api/version
    # Every time the connection to the server is verified: GET /api/version
    # When doing a chat: POST /api/chat
    # Method = GET or POST. URI = /api/xx
    
    logger.info(
        f"Received wakecheck request from {request.remote_addr} "
        f"for {REMOTE_IP}:{REMOTE_PORT}. Method: {orig_method}, URI: {orig_uri}"
    )

    # check for initial GET /api/version or /tags outside of cooldown
    if "GET" in orig_method:
        if not check_ignore_conditions(INIT_COOLDOWN):
            logger.info(
                f"Detected an initialization request outside of {INIT_COOLDOWN} second window. "
                f"Skipping WOL request; next {orig_method} {orig_uri} will wake remote.")
            return jsonify({"status": "wake skipped"}), 200


    # Check if remote is already awake
    if is_port_open(REMOTE_IP, REMOTE_PORT, timeout=1):
        logger.info(f"Target {REMOTE_IP}:{REMOTE_PORT} is already awake.")
        return jsonify({"status": "already awake"}), 200

    # None of the above passed? Send the WOL packet.
    # Poll until the port is open or timeout
    t_start = time.perf_counter()
    n, n_max = 0,5
    while n < n_max:
        # Send WOL packet
        logger.info(f"Sending WOL packet to {MAC_ADDRESS} for {REMOTE_IP}")
        send_magic_packet(MAC_ADDRESS)
        if is_port_open(REMOTE_IP, REMOTE_PORT, timeout=CHECK_INTERVAL):
            logger.info(f"Target {REMOTE_IP}:{REMOTE_PORT} is now awake.")
            return jsonify({"status": "woke up"}), 200  # returns out of the while loop once the host wakes up
        else:
            time.sleep(8)
            # is_port_open has 2 second timeout, and this also sleeps an additional 8 seconds for 10 seconds each loop.
            # with 2 second sleep, the program sent 3 WOL packets before gaming pc responded so it's set to 8 seconds
            # total timeout is 10*n_max secs
            n += 1
        time.sleep(CHECK_INTERVAL)
    t_end = int(time.perf_counter() - t_start)
    # if we get to here, the host has not woken up inside of the specific time interval
    logger.warning(
        f"Timeout: Target {REMOTE_IP}:{REMOTE_PORT} did not wake within {t_end}s"
    )
    return jsonify({"status": "timeout waiting for wake"}), 503


if __name__ == "__main__": 
    
    logger.info("Starting wakecheck service for ollama proxy...")
    logger.info(
        f"Configured to wake {REMOTE_IP}:{REMOTE_PORT} for Ollama traffic")
        # f"with MAC {MAC_ADDRESS}, timeout={CHECK_TIMEOUT}s"

    app.run(host="0.0.0.0", port=5000) 