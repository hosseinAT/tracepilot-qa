"""Black-box test against Docker Compose, using only the Python standard library."""

import json
from urllib.request import ProxyHandler, Request, build_opener

opener = build_opener(ProxyHandler({}))
for code, status in [("CAM-104", "grounded"), ("CAM-9999", "insufficient")]:
    req = Request(
        "http://127.0.0.1:8062/v1/investigate",
        json.dumps({"question": "Prüfbericht " + code}).encode(),
        {"Content-Type": "application/json"},
    )
    with opener.open(req, timeout=30) as resp:
        data = json.load(resp)
    assert data["state"] == status, data
    assert all(x["access"] == "qa" for x in data["citations"])
    if status == "grounded":
        assert data["case"] == code and len(data["citations"]) == 3
print("Docker passed: three sources, unknown code, no restricted tickets")
