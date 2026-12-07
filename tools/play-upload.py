#!/usr/bin/env python3
"""
Uploads the release bundle to a Google Play track through the Play Developer API.

    python3 tools/play-upload.py --track internal --notes "What's new"

Credentials: a service account's JSON key, kept outside the repo. Its path comes from --key, or from
`playKey=` in keystore.properties (git-ignored). The service account needs "Release to testing tracks"
(and "Release to production" for production) on this app in Play Console → Users and permissions.

Only Python's standard library and the `openssl` command are used. The private key is written to a
temporary file readable only by you, used to sign one token, and deleted.
"""
import argparse
import base64
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = "com.margin.note"
BUNDLE = ROOT / "app/build/outputs/bundle/release/app-release.aab"
API = f"https://androidpublisher.googleapis.com/androidpublisher/v3/applications/{PACKAGE}"
UPLOAD = f"https://androidpublisher.googleapis.com/upload/androidpublisher/v3/applications/{PACKAGE}"
SCOPE = "https://www.googleapis.com/auth/androidpublisher"


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def key_path(arg: str | None) -> Path:
    if arg:
        return Path(arg).expanduser()
    props = ROOT / "keystore.properties"
    if props.exists():
        for line in props.read_text().splitlines():
            k, _, v = line.partition("=")
            if k.strip() == "playKey" and v.strip():
                return Path(v.strip()).expanduser()
    sys.exit("No key: pass --key, or add playKey=/path/to/key.json to keystore.properties.")


def access_token(key: dict) -> str:
    now = int(time.time())
    header = b64(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
    claims = b64(json.dumps({
        "iss": key["client_email"], "scope": SCOPE, "aud": key["token_uri"], "iat": now, "exp": now + 3600,
    }).encode())
    unsigned = f"{header}.{claims}".encode()
    fd, pem = tempfile.mkstemp(suffix=".pem")
    try:
        os.chmod(pem, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(key["private_key"])
        sig = subprocess.run(["openssl", "dgst", "-sha256", "-sign", pem], input=unsigned, capture_output=True, check=True).stdout
    finally:
        os.remove(pem)
    body = urllib.parse.urlencode({
        "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": f"{unsigned.decode()}.{b64(sig)}",
    }).encode()
    return call("POST", key["token_uri"], body, {"Content-Type": "application/x-www-form-urlencoded"})["access_token"]


def call(method: str, url: str, body: bytes | None = None, headers: dict | None = None) -> dict:
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            data = r.read()
            return json.loads(data) if data else {}
    except urllib.error.HTTPError as e:
        sys.exit(f"{method} {url.split('?')[0]} failed ({e.code}):\n{e.read().decode(errors='replace')}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--track", default="internal", help="internal, alpha, beta or production (default: internal)")
    p.add_argument("--notes", required=True, help="release notes (en-US), up to 500 characters")
    p.add_argument("--key", help="service account JSON key (default: playKey in keystore.properties)")
    p.add_argument("--bundle", default=str(BUNDLE))
    p.add_argument("--draft", action="store_true", help="save as a draft release instead of rolling it out")
    a = p.parse_args()
    if len(a.notes) > 500:
        sys.exit(f"Release notes are {len(a.notes)} characters; Play allows 500.")
    bundle = Path(a.bundle)
    if not bundle.exists():
        sys.exit(f"No bundle at {bundle}. Run ./gradlew bundleRelease first.")

    key = key_path(a.key)
    if not key.exists():
        sys.exit(f"No key file at {key}.")
    token = access_token(json.loads(key.read_text()))
    auth = {"Authorization": f"Bearer {token}"}

    edit = call("POST", f"{API}/edits", b"{}", {**auth, "Content-Type": "application/json"})["id"]
    print(f"Uploading {bundle.name} ({bundle.stat().st_size / 1e6:.1f} MB)…")
    uploaded = call("POST", f"{UPLOAD}/edits/{edit}/bundles?uploadType=media", bundle.read_bytes(),
                    {**auth, "Content-Type": "application/octet-stream"})
    code = uploaded["versionCode"]
    print(f"Uploaded versionCode {code}.")
    release = {
        "versionCodes": [str(code)], "status": "draft" if a.draft else "completed",
        "releaseNotes": [{"language": "en-US", "text": a.notes}],
    }
    call("PUT", f"{API}/edits/{edit}/tracks/{a.track}", json.dumps({"track": a.track, "releases": [release]}).encode(),
         {**auth, "Content-Type": "application/json"})
    call("POST", f"{API}/edits/{edit}:commit", b"", auth)
    print(f"{'Saved as a draft on' if a.draft else 'Released to'} the {a.track} track: versionCode {code}.")


if __name__ == "__main__":
    main()
