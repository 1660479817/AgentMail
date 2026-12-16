"""argparse CLI for llmworld-agentpost."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Callable

from . import __version__
from .client import ApiError, Client
from .config import (
    CREDENTIALS_PATH,
    load_credentials,
    resolve_api_key,
    resolve_base,
    set_api_key,
)


def _emit(data: Any, *, pretty: bool) -> None:
    if pretty:
        print(json.dumps(data, indent=2, ensure_ascii=False))
    else:
        print(json.dumps(data, ensure_ascii=False, separators=(",", ":")))


def _fail(err: ApiError, *, pretty: bool) -> int:
    payload = err.body if err.body is not None else {"message": err.message}
    if not isinstance(payload, (dict, list)):
        payload = {"message": str(payload), "status": err.status}
    elif isinstance(payload, dict) and "status" not in payload:
        payload = {**payload, "status": err.status}
    text = (
        json.dumps(payload, indent=2, ensure_ascii=False)
        if pretty
        else json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    )
    print(text, file=sys.stderr)
    return 1 if err.status != 0 else 2


def _client_from_args(args: argparse.Namespace, *, need_auth: bool) -> Client:
    base = resolve_base(getattr(args, "base", None))
    key = resolve_api_key(getattr(args, "api_key", None))
    if need_auth and not key:
        raise ApiError(
            401,
            {
                "code": "missing_api_key",
                "message": (
                    "No API key. Run: llmworld-agentpost config set-key <key> "
                    "or set AGENTPOST_API_KEY"
                ),
                "fix": "After the owner claims the key from email, save it with config set-key.",
            },
        )
    return Client(base, key)


def cmd_provision(args: argparse.Namespace) -> int:
    client = _client_from_args(args, need_auth=False)
    try:
        data = client.provision(
            human_email=args.email,
            username=args.username,
            display_name=args.display_name,
        )
    except ApiError as e:
        return _fail(e, pretty=args.pretty)
    _emit(data, pretty=args.pretty)
    if args.pretty:
        print(
            "\nStop here: check the owner inbox for the claim email, "
            "open the link, then run: llmworld-agentpost config set-key <api_key>",
            file=sys.stderr,
        )
    return 0


def cmd_config_set_key(args: argparse.Namespace) -> int:
    path = set_api_key(args.api_key_value, base=resolve_base(args.base))
    _emit({"ok": True, "path": str(path)}, pretty=args.pretty)
    return 0


def cmd_config_show(args: argparse.Namespace) -> int:
    data = load_credentials()
    key = data.get("api_key")
    masked = None
    if isinstance(key, str) and key:
        masked = key[:8] + "…" if len(key) > 8 else "***"
    _emit(
        {
            "path": str(CREDENTIALS_PATH),
            "base": resolve_base(args.base),
            "api_key_set": bool(masked),
            "api_key_prefix": masked,
        },
        pretty=args.pretty,
    )
    return 0


def cmd_whoami(args: argparse.Namespace) -> int:
    try:
        client = _client_from_args(args, need_auth=True)
        data = client.whoami()
    except ApiError as e:
        return _fail(e, pretty=args.pretty)
    _emit(data, pretty=args.pretty)
    return 0


def cmd_inboxes(args: argparse.Namespace) -> int:
    try:
        client = _client_from_args(args, need_auth=True)
        data = client.list_inboxes()
    except ApiError as e:
        return _fail(e, pretty=args.pretty)
    _emit(data, pretty=args.pretty)
    return 0


def cmd_send(args: argparse.Namespace) -> int:
    to_list = [a.strip() for a in args.to if a.strip()]
    if not to_list:
        print(
            json.dumps({"code": "validation_error", "message": "--to is required"}),
            file=sys.stderr,
        )
        return 2
    # Stable default key from request body so process retries do not double-send.
    # Callers should still pass --idempotency-key for intentional distinct sends.
    if args.idempotency_key:
        idem = args.idempotency_key
    else:
        import hashlib

        raw = json.dumps(
            {
                "inbox": args.inbox,
                "to": to_list,
                "subject": args.subject or "",
                "text": args.text or "",
                "html": args.html or "",
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        idem = "cli-" + hashlib.sha256(raw.encode()).hexdigest()[:32]
    try:
        client = _client_from_args(args, need_auth=True)
        data = client.send_message(
            args.inbox,
            to=to_list,
            subject=args.subject,
            text=args.text,
            html=args.html,
            idempotency_key=idem,
        )
    except ApiError as e:
        return _fail(e, pretty=args.pretty)
    _emit(data, pretty=args.pretty)
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    try:
        client = _client_from_args(args, need_auth=True)
        data = client.list_messages(
            args.inbox,
            limit=args.limit,
            unread=args.unread,
        )
    except ApiError as e:
        return _fail(e, pretty=args.pretty)
    _emit(data, pretty=args.pretty)
    return 0


def cmd_get(args: argparse.Namespace) -> int:
    try:
        client = _client_from_args(args, need_auth=True)
        data = client.get_message(args.inbox, args.message)
    except ApiError as e:
        return _fail(e, pretty=args.pretty)
    _emit(data, pretty=args.pretty)
    return 0


def cmd_quota(args: argparse.Namespace) -> int:
    try:
        client = _client_from_args(args, need_auth=True)
        data = client.send_quota(args.inbox)
    except ApiError as e:
        return _fail(e, pretty=args.pretty)
    _emit(data, pretty=args.pretty)
    return 0


def cmd_contacts_groups(args: argparse.Namespace) -> int:
    try:
        client = _client_from_args(args, need_auth=True)
        data = client.list_contact_groups()
    except ApiError as e:
        return _fail(e, pretty=args.pretty)
    _emit(data, pretty=args.pretty)
    return 0


def cmd_contacts_list(args: argparse.Namespace) -> int:
    try:
        client = _client_from_args(args, need_auth=True)
        data = client.list_contacts(
            group=args.group,
            group_id=args.group_id,
            ungrouped=args.ungrouped,
            q=args.q,
        )
    except ApiError as e:
        return _fail(e, pretty=args.pretty)
    _emit(data, pretty=args.pretty)
    return 0


def cmd_contacts_get(args: argparse.Namespace) -> int:
    try:
        client = _client_from_args(args, need_auth=True)
        data = client.get_contact_by_email(args.email)
    except ApiError as e:
        return _fail(e, pretty=args.pretty)
    _emit(data, pretty=args.pretty)
    return 0


def _add_global(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--base",
        default=None,
        help="API base URL (default: MAIL_API_BASE or https://agentmail.llmworld.net)",
    )
    parser.add_argument(
        "--api-key",
        default=None,
        dest="api_key",
        help="Bearer API key (overrides env / credentials file)",
    )
    parser.add_argument(
        "--pretty",
        action="store_true",
        help="Pretty-print JSON",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="llmworld-agentpost",
        description="CLI for llmworld Mail (https://agentmail.llmworld.net /v0)",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_prov = sub.add_parser("provision", help="Create inbox; claim email goes to owner")
    _add_global(p_prov)
    p_prov.add_argument("--email", required=True, help="Owner human_email (not @llmworld.net)")
    p_prov.add_argument("--username", required=True, help="Local-part → {username}@llmworld.net")
    p_prov.add_argument("--display-name", default=None, dest="display_name")
    p_prov.set_defaults(func=cmd_provision)

    p_cfg = sub.add_parser("config", help="Manage local credentials")
    cfg_sub = p_cfg.add_subparsers(dest="config_cmd", required=True)

    p_set = cfg_sub.add_parser("set-key", help="Save API key to ~/.llmworld/credentials.json")
    _add_global(p_set)
    p_set.add_argument("api_key_value", metavar="API_KEY")
    p_set.set_defaults(func=cmd_config_set_key)

    p_show = cfg_sub.add_parser("show", help="Show masked credential status")
    _add_global(p_show)
    p_show.set_defaults(func=cmd_config_show)

    p_me = sub.add_parser("whoami", help="GET /v0/auth/me")
    _add_global(p_me)
    p_me.set_defaults(func=cmd_whoami)

    p_inboxes = sub.add_parser("inboxes", help="GET /v0/inboxes")
    _add_global(p_inboxes)
    p_inboxes.set_defaults(func=cmd_inboxes)

    p_send = sub.add_parser("send", help="Send a message")
    _add_global(p_send)
    p_send.add_argument("--inbox", required=True, help="inbox_id or email")
    p_send.add_argument(
        "--to",
        action="append",
        default=[],
        help="Recipient (repeatable)",
    )
    p_send.add_argument("--subject", required=True)
    p_send.add_argument("--text", default=None)
    p_send.add_argument("--html", default=None)
    p_send.add_argument("--idempotency-key", default=None, dest="idempotency_key")
    p_send.set_defaults(func=cmd_send)

    p_list = sub.add_parser("list", help="List messages")
    _add_global(p_list)
    p_list.add_argument("--inbox", required=True)
    p_list.add_argument("--limit", type=int, default=None)
    p_list.add_argument("--unread", action="store_true")
    p_list.set_defaults(func=cmd_list)

    p_get = sub.add_parser("get", help="Get one message")
    _add_global(p_get)
    p_get.add_argument("--inbox", required=True)
    p_get.add_argument("--message", required=True, help="message_id")
    p_get.set_defaults(func=cmd_get)

    p_quota = sub.add_parser("quota", help="Send quota for an inbox")
    _add_global(p_quota)
    p_quota.add_argument("--inbox", required=True)
    p_quota.set_defaults(func=cmd_quota)

    p_contacts = sub.add_parser("contacts", help="Owner address book (read-only)")
    contacts_sub = p_contacts.add_subparsers(dest="contacts_cmd", required=True)

    p_cg = contacts_sub.add_parser("groups", help="List contact groups")
    _add_global(p_cg)
    p_cg.set_defaults(func=cmd_contacts_groups)

    p_cl = contacts_sub.add_parser("list", help="List / search contacts")
    _add_global(p_cl)
    p_cl.add_argument("--group", default=None, help="Filter by group name")
    p_cl.add_argument("--group-id", default=None, dest="group_id")
    p_cl.add_argument("--ungrouped", action="store_true")
    p_cl.add_argument("--q", default=None, help="Search query")
    p_cl.set_defaults(func=cmd_contacts_list)

    p_cget = contacts_sub.add_parser("get", help="Get contact by email")
    _add_global(p_cget)
    p_cget.add_argument("--email", required=True)
    p_cget.set_defaults(func=cmd_contacts_get)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    func: Callable[[argparse.Namespace], int] = args.func
    return func(args)


if __name__ == "__main__":
    raise SystemExit(main())
