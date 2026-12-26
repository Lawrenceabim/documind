"""Upload a file to a running stack and search it, like a person using the docs page.

Usage: python smoke_test.py EMAIL PASSWORD. Needs only the standard library.
"""

import http.cookiejar
import json
import sys
import time
import urllib.parse
import urllib.request

BASE = "http://localhost:8000"
cookies = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cookies))


def call(path: str, body: bytes | None = None, content_type: str = "application/json") -> bytes:
    headers = {"Content-Type": content_type, "Referer": BASE}
    headers |= {"X-CSRFToken": c.value or "" for c in cookies if c.name == "csrftoken"}
    request = urllib.request.Request(BASE + path, data=body, headers=headers)
    with opener.open(request, timeout=10) as response:
        return response.read()


def call_json(path: str, body: dict[str, str] | None = None) -> dict:
    return json.loads(call(path, json.dumps(body).encode() if body else None))


email, password = sys.argv[1:]
call("/admin/login/")  # sets the CSRF cookie
fields = {"username": email, "password": password, "next": "/admin/"}
login = urllib.parse.urlencode(fields).encode()
call("/admin/login/", login, "application/x-www-form-urlencoded")

org = call_json("/api/v1/organisations/", {"name": "Smoke test"})
kbs = f"/api/v1/organisations/{org['id']}/knowledge-bases/"
kb = kbs + call_json(kbs, {"name": "Policies"})["id"] + "/"

form = (
    '--x\r\nContent-Disposition: form-data; name="file"; filename="policy.txt"\r\n\r\n'
    "Damaged goods can be returned for a refund.\r\n--x--\r\n"
)
document = json.loads(call(kb + "documents/", form.encode(), "multipart/form-data; boundary=x"))
for _ in range(30):
    if document["status"] != "pending":
        break
    time.sleep(1)
    document = call_json(f"{kb}documents/{document['id']}/")
assert document["status"] == "ready", document

results = call_json(kb + "search/?q=" + urllib.parse.quote("How do I get a refund?"))["results"]
assert [r["document_name"] for r in results] == ["policy.txt"], results
by_meaning = call_json(kb + "search/?mode=semantic&q=" + urllib.parse.quote("money back"))["results"]
assert [r["document_name"] for r in by_meaning] == ["policy.txt"], by_meaning
print("Uploaded, indexed and found:", results[0]["text"])
