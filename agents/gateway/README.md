# Gateway agent

M3 adds enrollment, heartbeat, inventory, and allowlisted `device.get_health` diagnostics.

- `simulator/` runs a labeled simulator device for AC-20. It does not invent phone battery or model data.
- `agent.py` is the host agent. It detects local `adb devices` and runs only fixed diagnostic commands.
- ADB must stay on the local device-management host. Do not publish TCP/5555 or enable wireless ADB for this platform.

Install on the first supported host OS after creating an enrollment token in Device Manager:

```bash
set AMAP_API_BASE_URL=http://localhost:8000
set AMAP_ENROLLMENT_TOKEN=amap_enroll_...
python agents/gateway/agent.py
```

Real Android pairing and multi-network Tailscale tests stay blocked until the owner provides authorized devices and distinct networks.
