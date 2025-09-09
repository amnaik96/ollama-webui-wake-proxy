# Overview
This docker app will automatically wake a remote machine to proxy traffic to it from some "client". It's a lightweight combination of an NGINX instance that "authenticates" a connection via a python script (wakecheck.py).


This was developed to orchestrate a connection between a Linux server running Open WebUI and a power-hungry workstation that is kept asleep to save power. This app has to run on the "man in the middle" device (this was run on a raspberry pi but it can be anything networked of course) that intercepts the traffic from Open WebUI and proxies it to the workstation.  

Crappy diagram:  Server Open WebUI ("Client") --> Device Running this App ("Host") <---> Workstation ("Remote")

This guide assumes that the Remote machine is already configured to Wake on LAN and has an Ollama instance running.

# Build directions
This proxy app has two parts: an nginx instance that proxies traffic from the "Client" through the "Host" to the "Remote", and a python script that wakes up the "Remote" machine if needed. The required environment variables are in **example_.env**. 

The docker-compose expects the following files:
 - wakecheck/wakecheck.py (should not need to touch)
 - wakecheck/Dockerfile  (should not need to touch)
    - The dockerfile uses **uv** and a built-in Python distribution (3.11-slim), so all dependencies are installed there.
 - .env (rename/copy **example_.env**)
 - nginx.conf
    - Need to add the "Remote" machine's IP:PORT *MANUALLY* in line 9: ```proxy_pass http://<REMOTE IP>:<REMOTE PORT>;```. I haven't figured out how to pass the docker .env variables through to here yet.

Run with ```docker compose up -d --build```. Add a ```--force-recreate``` to the end if you made changes and need to apply them. If it initalized properly, there should be two new containers: **nginx-ollama-proxy** and **wakecheck**.

# Open WebUI Directions
Go to Settings --> Admin Settings --> Connections.

Add the "Host" IP address and port as a connection. This port is configured in the "nginx" part of the docker-compose. I recommend testing this connection while the "Remote" is awake to make sure the handshake between the "Host", "Client", and "Remote" is working correctly. If all is well, you should see the connection verified and your LLM models on "Remote" will pop up. 

You can get Open WebUI from: https://github.com/open-webui/open-webui

Please see https://docs.openwebui.com/ for more on how to use it.

# Ollama via WSL
WSL on Windows 11 uses a different IP address than the Windows PC itself. This IP address is not easily accessible to other devices, so to connect a Linux-based server to the Windows machine, the Ollama port on WSL has to essentially be proxied back to the Windows stack. At least, that's how I understand it.

The windows machine treats WSL as localhost, so localhost:11434 just works on the workstation. But, other machines on the network can't reach WSL IP and the Windows IP doesn't broadcast the 11434 WSL port on the network....

## Goal
Pass through OLLAMA running on WSL port 11434 to show up as <Windows IP>:11434.

## Steps
Check WSL's bridged IP address:
```bash
ip addr | grep -i eth0  # eth0 should be the passed through network adapter
```
It may change on reboot, but so far (one week as of Sept 8, 2025) no issues.

Run this in powershell with admin permissions to proxy the WSL port back through to the Windows network stack.
```powershell
netsh interface portproxy add v4tov4 listenport=11434 listenaddress=0.0.0.0 connectport=11434 connectaddress=<WSL IP>
```

Now, allow the proxied port through the firewall.

```powershell
netsh advfirewall firewall add rule name="Ollama Port 11434" dir=in action=allow protocol=TCP localport=11434  # need to also allow through firewall after passing with portproxy
```
You should now be able to set up Open WebUI as detailed above.

# Ollama via Linux or MacOS
I have only run this to connect to a "Remote" running Ollama on WSL, but since Ollama runs natively on both of these platforms, simply using the "Remote" machine's IP address and Ollama port should just work...




