"""Upload files to a running stack, search them and ask questions, like a person would.

Usage: python smoke_test.py EMAIL PASSWORD. Needs only the standard library.
"""

import http.cookiejar
import json
import pathlib
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "http://localhost:8000"
cookies = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cookies))


def call(path: str, body: bytes | None = None, content_type: str = "application/json") -> bytes:
    headers = {"Content-Type": content_type, "Referer": BASE}
    headers |= {"X-CSRFToken": c.value or "" for c in cookies if c.name == "csrftoken"}
    request = urllib.request.Request(BASE + path, data=body, headers=headers)
    with opener.open(request, timeout=200) as response:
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


def upload(name: str, content: bytes, path: str = "documents/") -> str:
    """Upload a file, wait until it can be searched and return the document's id."""
    header = f'Content-Disposition: form-data; name="file"; filename="{name}"'
    form = f"--boundary\r\n{header}\r\n\r\n".encode() + content + b"\r\n--boundary--\r\n"
    response = call(kb + path, form, "multipart/form-data; boundary=boundary")
    document = json.loads(response)
    for _ in range(30):
        if document["status"] != "pending":
            break
        time.sleep(1)
        document = call_json(f"{kb}documents/{document['id']}/")
    assert document["status"] == "ready", document
    return document["id"]


policy = upload("policy.txt", b"Damaged goods can be returned for a refund.")
assert upload("copy.txt", b"Damaged goods can be returned for a refund.") == policy

results = call_json(kb + "search/?q=" + urllib.parse.quote("How do I get a refund?"))["results"]
assert [r["document_name"] for r in results] == ["policy.txt"], results
by_meaning = call_json(kb + "search/?mode=semantic&q=" + urllib.parse.quote("money back"))[
    "results"
]
assert [r["document_name"] for r in by_meaning] == ["policy.txt"], by_meaning

upload("policy.txt", b"Broken goods are replaced for free.", f"documents/{policy}/versions/")
updated = call_json(kb + "search/?q=goods")["results"]
assert [r["text"] for r in updated] == ["Broken goods are replaced for free."], updated

samples = pathlib.Path(__file__).parents[2] / "backend/tests/data"
for name in ("travel-policy.pdf", "barista-guide.docx", "customer-faq.md"):
    upload(name, (samples / name).read_bytes())
hotel = call_json(kb + "search/?q=" + urllib.parse.quote("hotel limit in Paris"))["results"][0]
assert (hotel["document_name"], hotel["page_start"]) == ("travel-policy.pdf", 2), hotel

upload("company-handbook.txt", (samples / "company-handbook.txt").read_bytes())
holiday = call_json(kb + "answers/", {"question": "How many days of holiday do I get?"})
assert holiday["answered"] and "28" in holiday["answer"], holiday
[source, *_] = holiday["citations"]
assert source["passage"]["document_name"] == "company-handbook.txt", source
assert source["quote"] in source["passage"]["text"], source
unknown = call_json(kb + "answers/", {"question": "How many days of parental leave do I get?"})
assert (unknown["answered"], unknown["citations"]) == (False, []), unknown
print("Asked:", holiday["answer"], "/", source["quote"], "/", unknown["answer"])

german = "Beschädigte Ware kann innerhalb von 30 Tagen zurückgegeben werden."
upload("rueckgabe.txt", german.encode())
question = "Wie lange kann ich kaputte Sachen umtauschen?"
umtausch = call_json(kb + "search/?q=" + urllib.parse.quote(question))["results"][0]
assert umtausch["document_name"] == "rueckgabe.txt", umtausch
antwort = call_json(kb + "answers/", {"question": question})
assert antwort["answered"] and "30 Tage" in antwort["answer"], antwort
print("Gefragt:", antwort["answer"])

# A program with an API key and no cookies.
keys = f"/api/v1/organisations/{org['id']}/api-keys/"
key = call_json(keys, {"name": "Smoke test", "access": "read"})


def status_with_key(path: str, method: str = "GET") -> int:
    headers = {"Authorization": f"Bearer {key['key']}"}
    request = urllib.request.Request(BASE + path, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code


assert status_with_key(kb + "search/?q=goods") == 200
assert status_with_key(f"{kb}documents/{policy}/", "DELETE") == 403
assert call_json(keys)["results"][0]["last_used_at"]
csrf = {c.name: c.value or "" for c in cookies}["csrftoken"]
revoke = urllib.request.Request(
    f"{BASE}{keys}{key['id']}/",
    headers={"X-CSRFToken": csrf, "Referer": BASE},
    method="DELETE",
)
opener.open(revoke, timeout=10).close()
assert status_with_key(kb + "search/?q=goods") == 401

usage = call_json(f"/api/v1/organisations/{org['id']}/usage/")
assert usage["uploads"]["used"] == 8, usage
assert usage["answers"]["used"] == 3, usage

print("Uploaded, indexed and found:", results[0]["text"], "/", hotel["section_path"])
