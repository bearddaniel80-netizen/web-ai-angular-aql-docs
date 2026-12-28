
"""Dev-only check: PKCE sign-in without a browser, then call the MCP server."""
import base64, hashlib, html, json, os, re, secrets, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

PUBLIC = "http://localhost:8081"  # the hostname Keycloak puts in its URLs
KC = os.environ.get("KC_URL", "http://keycloak:8080")
MCP = os.environ.get("MCP_URL", "http://fastapi:8000/mcp")
BASE = f"{KC}/realms/aql/protocol/openid-connect"
CLIENT, REDIRECT = "aql-mcp-client", "http://127.0.0.1:8765/callback"

def read_secret(name: str) -> str:
    path = f"/run/secrets/{name}"

    if os.path.exists(path):
        return Path(path).read_text().strip()

    # Useful for local development outside Docker
    return os.environ[name]

KC_BOOTSTRAP_ADMIN_PASSWORD = read_secret("keycloak_root_password")

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


opener = urllib.request.build_opener(NoRedirect)


def send(url, data=None, headers=None):
    request = urllib.request.Request(url, data, headers or {})
    try:
        response = opener.open(request, timeout=30)
    except urllib.error.HTTPError as error:
        response = error
    return response.status, response.headers, response.read().decode()


def wait_for(url):
    for _ in range(90):
        try:
            if send(url)[0] < 500:
                return
        except OSError:
            pass
        time.sleep(2)
    raise SystemExit(f"Timed out waiting for {url}")


def get_token():
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    status, headers, page = send(f"{BASE}/auth?" + urllib.parse.urlencode({
        "client_id": CLIENT, "response_type": "code", "redirect_uri": REDIRECT,
        "scope": "tickets:read", "state": secrets.token_urlsafe(16),
        "code_challenge": challenge, "code_challenge_method": "S256",
    }))
    form = re.search(r'<form[^>]*id="kc-form-login"[^>]*action="([^"]+)"', page)
    if not form:
        raise SystemExit(f"No login form (HTTP {status})")
    # Keycloak marks cookies Secure, so pass them back by hand over plain HTTP
    cookies = "; ".join(c.split(";")[0] for c in headers.get_all("Set-Cookie", []))
    status, headers, _ = send(
        html.unescape(form.group(1)).replace(PUBLIC, KC),
        urllib.parse.urlencode({"username": "dev", "password": KC_BOOTSTRAP_ADMIN_PASSWORD}).encode(),
        {"Cookie": cookies},
    )
    query = urllib.parse.parse_qs(urllib.parse.urlparse(headers.get("Location", "")).query)
    if "code" not in query:
        raise SystemExit(f"Sign-in failed (HTTP {status})")
    status, _, body = send(f"{BASE}/token", urllib.parse.urlencode({
        "grant_type": "authorization_code", "client_id": CLIENT, "redirect_uri": REDIRECT,
        "code": query["code"][0], "code_verifier": verifier,
    }).encode())
    if status != 200:
        raise SystemExit(f"Token request failed: {status} {body}")
    return json.loads(body)["access_token"]


def list_tools(token=None):
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    status, _, body = send(MCP, json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).encode(), headers)
    return status, body


if __name__ == "__main__":
    wait_for(f"{KC}/realms/aql/.well-known/openid-configuration")
    wait_for(MCP.replace("/mcp", "/health"))
    status, _ = list_tools()
    print("without token:", status)
    assert status == 401
    status, body = list_tools(get_token())
    print("with token:", status, body)
    assert status == 200
