import os
import time
import socket
import logging
from flask import Flask, jsonify, request
import requests
from wakeonlan import send_magic_packet
# thanks chatgpt, I didn't know Flask...

# --- Configure logging ---
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)

logger = logging.getLogger(__name__)


app = Flask(__name__)

# Uses environment variables from the docker compose file, or defaults as written
REMOTE_IP = os.getenv("REMOTE_IP", "192.168.50.100")
REMOTE_PORT = int(os.getenv("REMOTE_PORT", "11434"))
MAC_ADDRESS = os.getenv("MAC_ADDRESS", "E0:D5:5E:2A:49:1A")

CHECK_TIMEOUT = int(os.getenv("CHECK_TIMEOUT", "30"))  # timeout to wait for the port to open, seconds
CHECK_INTERVAL = float(os.getenv("CHECK_INTERVAL", "2"))  # interval before trying again.


def is_port_open(host, port, timeout=1):
    """Return True if TCP port is open, else False."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


@app.route("/wakecheck")  # flask decorator -- shorthand for some boilerplate
def wakecheck():
    logger.info(
        f"Received wakecheck request from {request.remote_addr} "
        f"for {REMOTE_IP}:{REMOTE_PORT}"
    )

    # Already awake?
    if is_port_open(REMOTE_IP, REMOTE_PORT, timeout=1):
        logger.info(f"Target {REMOTE_IP}:{REMOTE_PORT} is already awake.")
        return jsonify({"status": "already awake"}), 200
    
    # A couple different ways to send the packet then check if it worked. 
    
    # Poll until the port is open or timeout
    # start = time.time()
    n, n_max = 0,5
    while n < n_max:
        # Send WOL packet
        logger.info(f"Sending WOL packet to {MAC_ADDRESS} for {REMOTE_IP}")
        send_magic_packet(MAC_ADDRESS)
        if is_port_open(REMOTE_IP, REMOTE_PORT, timeout=2):
            logger.info(f"Target {REMOTE_IP}:{REMOTE_PORT} is now awake.")
            # post to ntfy 
            requests.post("https://ntfy.local.amnserv.xyz/VADER_STATUS", data="VADER woken up for LLM query".encode(encoding='utf-8'))
            return jsonify({"status": "woke up"}), 200  # returns out of the while loop once the host wakes up
        else:
            time.sleep(8)
            # is_port_open has 2 second timeout, and this also sleeps an additional 8 seconds for 10 seconds each loop.
            # with 2 second sleep, the program sent 3 WOL packets before gaming pc responded so it's set to 8 seconds
            # total timeout is 10*n_max secs
            n += 1
        time.sleep(CHECK_INTERVAL)

    # if we get to here, the host has not woken up inside of the specific time interval
    logger.warning(
        f"Timeout: Target {REMOTE_IP}:{REMOTE_PORT} did not wake within {CHECK_TIMEOUT}s"
    )
    # post to ntfy 
    requests.post("https://ntfy.local.amnserv.xyz/VADER_STATUS", data="VADER failed to wake (Attempted for LLM query)".encode(encoding='utf-8'))
    return jsonify({"status": "timeout waiting for wake"}), 503


if __name__ == "__main__": 
    
    logger.info("Starting wakecheck service for ollama proxy...")
    logger.info(
        f"Configured to wake {REMOTE_IP}:{REMOTE_PORT} for Ollama traffic")
        # f"with MAC {MAC_ADDRESS}, timeout={CHECK_TIMEOUT}s"

    app.run(host="0.0.0.0", port=5000) 