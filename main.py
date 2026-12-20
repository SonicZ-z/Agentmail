#!/usr/bin/env python3
import argparse
import getpass
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://tempmailapi.io.vn/public_api.php"
API_KEY = "PUT YOUR API HERE!! "
KEY_FILE = Path.home() / ".config" / "agentmail" / "key"
C = "\033["


def paint(text, code):
    return f"{C}{code}m{text}{C}0m" if sys.stdout.isatty() else str(text)


def key_value():
    value = os.environ.get("AGENTMAIL_API_KEY", "").strip()
    if not value and KEY_FILE.is_file():
        value = KEY_FILE.read_text().strip()
    return value or API_KEY


def request(action, **params):
    query = {"action": action, **params}
    if action != "domains":
        key = key_value()
        if not key:
            raise RuntimeError("API key missing. Run: agentmail key set")
        query["api_key"] = key
    url = API + "?" + urllib.parse.urlencode(query)
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "agentmail/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=25) as response:
            raw = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            data = json.loads(raw)
        except ValueError:
            data = {"error": raw or str(exc)}
        raise RuntimeError(json.dumps(data, ensure_ascii=False)) from None
    except (urllib.error.URLError, TimeoutError) as exc:
        raise RuntimeError(f"Connection failed: {exc}") from None
    try:
        data = json.loads(raw)
    except ValueError:
        raise RuntimeError(f"API returned non-JSON: {raw[:300]}") from None
    if isinstance(data, dict) and (data.get("success") is False or data.get("status") == "error"):
        raise RuntimeError(json.dumps(data, ensure_ascii=False))
    return data


def show(data):
    print(json.dumps(data, ensure_ascii=False, indent=2))


def messages(data):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for name in ("emails", "messages", "data"):
            value = data.get(name)
            if isinstance(value, list):
                return value
    return []


def run(args):
    if args.command == "key":
        if args.key_action == "set":
            value = getpass.getpass("API key: ").strip()
            if not value:
                raise RuntimeError("API key cannot be empty")
            KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
            KEY_FILE.write_text(value + "\n")
            KEY_FILE.chmod(0o600)
            print(paint("✓", "32") + " key saved")
        elif args.key_action == "clear":
            KEY_FILE.unlink(missing_ok=True)
            print(paint("✓", "32") + " saved key removed")
        return
    if args.command == "domains":
        show(request("domains"))
    elif args.command == "create":
        params = {k: v for k, v in {"domain": args.domain, "user": args.user}.items() if v}
        data = request("create", **params)
        print(paint(data.get("email", "created"), "36") if isinstance(data, dict) else "created")
        if isinstance(data, dict) and data.get("password"):
            print(data["password"])
        elif not isinstance(data, dict) or not data.get("email"):
            show(data)
    elif args.command == "list":
        show(request("list", email=args.email, limit=args.limit))
    elif args.command == "read":
        target = {"uid": args.uid} if args.uid else {"id": args.id}
        show(request("read", email=args.email, **target))
    elif args.command == "delete":
        target = {"uid": args.uid} if args.uid else {"id": args.id}
        show(request("delete_mail", email=args.email, **target))
    elif args.command == "wait":
        seen = {str(m.get("uid", m.get("id", ""))) for m in messages(request("list", email=args.email, limit=100))}
        started = time.monotonic()
        print(paint(f"watching {args.email}", "36"))
        while not args.timeout or time.monotonic() - started < args.timeout:
            time.sleep(args.interval)
            current = messages(request("list", email=args.email, limit=100))
            for item in reversed(current):
                ident = str(item.get("uid", item.get("id", "")))
                if ident and ident not in seen:
                    seen.add(ident)
                    target = {"uid": item["uid"]} if item.get("uid") is not None else {"id": item.get("id")}
                    show(request("read", email=args.email, **target))


def parser():
    p = argparse.ArgumentParser(prog="agentmail", description="Temporary inbox CLI")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("domains")
    create = sub.add_parser("create")
    create.add_argument("--domain")
    create.add_argument("--user")
    listing = sub.add_parser("list")
    listing.add_argument("email")
    listing.add_argument("--limit", type=int, default=20)
    read = sub.add_parser("read")
    read.add_argument("email")
    target = read.add_mutually_exclusive_group(required=True)
    target.add_argument("--uid")
    target.add_argument("--id", type=int)
    delete = sub.add_parser("delete")
    delete.add_argument("email")
    target = delete.add_mutually_exclusive_group(required=True)
    target.add_argument("--uid")
    target.add_argument("--id", type=int)
    wait = sub.add_parser("wait")
    wait.add_argument("email")
    wait.add_argument("--interval", type=int, default=5)
    wait.add_argument("--timeout", type=int, default=180, help="seconds; 0 waits indefinitely")
    key = sub.add_parser("key")
    key_actions = key.add_subparsers(dest="key_action", required=True)
    key_actions.add_parser("set")
    key_actions.add_parser("clear")
    return p


def main():
    args = parser().parse_args()
    try:
        run(args)
    except KeyboardInterrupt:
        print("\n" + paint("stopped", "90"))
    except (RuntimeError, OSError) as exc:
        print(paint("error", "31") + f"  {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
