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
                "fix": "Copy the api_key from the owner email body, then save it with config set-key.",
            },
        )
    return Client(base, key)


def _run(args: argparse.Namespace, fn: Callable[[Client], Any], *, need_auth: bool = True) -> int:
    try:
        client = _client_from_args(args, need_auth=need_auth)
        data = fn(client)
    except ApiError as e:
        return _fail(e, pretty=args.pretty)
    _emit(data, pretty=args.pretty)
    return 0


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
            "\nStop here: the full api_key is in the email body sent to the owner "
            "(not a claim link). Copy it, then run: "
            "llmworld-agentpost config set-key <api_key>",
            file=sys.stderr,
        )
    return 0


def cmd_capabilities(args: argparse.Namespace) -> int:
    return _run(args, lambda c: c.capabilities(), need_auth=False)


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
    return _run(args, lambda c: c.whoami())


def cmd_inboxes(args: argparse.Namespace) -> int:
    return _run(args, lambda c: c.list_inboxes())


def cmd_inbox_create(args: argparse.Namespace) -> int:
    return _run(
        args,
        lambda c: c.create_inbox(username=args.username, display_name=args.display_name),
    )


def cmd_inbox_update(args: argparse.Namespace) -> int:
    if (
        args.display_name is None
        and args.bio is None
        and args.daily_send_limit is None
        and args.storage_quota_bytes is None
    ):
        print(
            json.dumps(
                {
                    "code": "validation_error",
                    "message": "at least one of --display-name, --bio, --daily-send-limit, --storage-quota-bytes",
                }
            ),
            file=sys.stderr,
        )
        return 2
    return _run(
        args,
        lambda c: c.update_inbox(
            args.inbox,
            display_name=args.display_name,
            bio=args.bio,
            daily_send_limit=args.daily_send_limit,
            storage_quota_bytes=args.storage_quota_bytes,
        ),
    )


def cmd_inbox_delete(args: argparse.Namespace) -> int:
    return _run(
        args,
        lambda c: c.delete_inbox(args.inbox, confirm_token=args.confirm_token),
    )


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
    return _run(
        args,
        lambda c: c.list_messages(args.inbox, limit=args.limit, unread=args.unread),
    )


def cmd_get(args: argparse.Namespace) -> int:
    return _run(args, lambda c: c.get_message(args.inbox, args.message))


def cmd_reply(args: argparse.Namespace) -> int:
    return _run(
        args,
        lambda c: c.reply_message(
            args.inbox,
            args.message,
            text=args.text,
            html=args.html,
            reply_all=False,
        ),
    )


def cmd_reply_all(args: argparse.Namespace) -> int:
    return _run(
        args,
        lambda c: c.reply_message(
            args.inbox,
            args.message,
            text=args.text,
            html=args.html,
            reply_all=True,
        ),
    )


def cmd_forward(args: argparse.Namespace) -> int:
    to_list = [a.strip() for a in (args.to or []) if a.strip()]
    if not to_list:
        print(
            json.dumps({"code": "validation_error", "message": "--to is required"}),
            file=sys.stderr,
        )
        return 2
    return _run(
        args,
        lambda c: c.forward_message(
            args.inbox,
            args.message,
            to=to_list,
            subject=args.subject,
            text=args.text,
            html=args.html,
        ),
    )


def cmd_mark(args: argparse.Namespace) -> int:
    add = [x for x in (args.add_labels or []) if x]
    remove = [x for x in (args.remove_labels or []) if x]
    if not add and not remove:
        print(
            json.dumps(
                {
                    "code": "validation_error",
                    "message": "at least one of --add / --remove is required",
                }
            ),
            file=sys.stderr,
        )
        return 2
    return _run(
        args,
        lambda c: c.update_message_labels(
            args.inbox,
            args.message,
            add_labels=add or None,
            remove_labels=remove or None,
        ),
    )


def cmd_attachment(args: argparse.Namespace) -> int:
    return _run(
        args,
        lambda c: c.get_attachment(args.inbox, args.message, args.attachment),
    )


def cmd_threads(args: argparse.Namespace) -> int:
    return _run(args, lambda c: c.list_threads(args.inbox, limit=args.limit))


def cmd_quota(args: argparse.Namespace) -> int:
    return _run(args, lambda c: c.send_quota(args.inbox))


def cmd_contacts_groups(args: argparse.Namespace) -> int:
    return _run(args, lambda c: c.list_contact_groups(inbox_id=args.inbox))


def cmd_contacts_list(args: argparse.Namespace) -> int:
    return _run(
        args,
        lambda c: c.list_contacts(
            inbox_id=args.inbox,
            group=args.group,
            group_id=args.group_id,
            ungrouped=args.ungrouped,
            q=args.q,
        ),
    )


def cmd_contacts_get(args: argparse.Namespace) -> int:
    return _run(
        args, lambda c: c.get_contact_by_email(args.email, inbox_id=args.inbox)
    )


def cmd_contacts_create(args: argparse.Namespace) -> int:
    return _run(
        args,
        lambda c: c.create_contact(
            email=args.email,
            inbox_id=args.inbox,
            display_name=args.display_name,
            note=args.note,
            organization=args.organization,
            relation=args.relation,
        ),
    )


def cmd_contacts_update(args: argparse.Namespace) -> int:
    return _run(
        args,
        lambda c: c.update_contact(
            args.contact_id,
            inbox_id=args.inbox,
            email=args.email,
            display_name=args.display_name,
            note=args.note,
            organization=args.organization,
            relation=args.relation,
        ),
    )


def cmd_contacts_delete(args: argparse.Namespace) -> int:
    return _run(
        args, lambda c: c.delete_contact(args.contact_id, inbox_id=args.inbox)
    )


def cmd_webhooks_list(args: argparse.Namespace) -> int:
    return _run(args, lambda c: c.list_webhooks())


def cmd_webhooks_create(args: argparse.Namespace) -> int:
    events = [x for x in (args.event or []) if x]
    inboxes = [x for x in (args.inbox or []) if x]
    return _run(
        args,
        lambda c: c.create_webhook(
            url=args.url,
            event_types=events or None,
            inbox_ids=inboxes or None,
        ),
    )


def cmd_webhooks_delete(args: argparse.Namespace) -> int:
    return _run(args, lambda c: c.delete_webhook(args.webhook))


def cmd_rotate_key(args: argparse.Namespace) -> int:
    return _run(
        args,
        lambda c: c.rotate_key(args.inbox, confirm_token=args.confirm_token),
    )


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


def _add_inbox_flag(parser: argparse.ArgumentParser, *, required: bool = False) -> None:
    parser.add_argument(
        "--inbox",
        required=required,
        default=None,
        help="inbox_id or email (required for organization-scoped keys)",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="llmworld-agentpost",
        description="CLI for llmworld Mail (https://agentmail.llmworld.net /v0)",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_prov = sub.add_parser("provision", help="Create inbox; api_key emailed to owner")
    _add_global(p_prov)
    p_prov.add_argument("--email", required=True, help="Owner human_email (not @llmworld.net)")
    p_prov.add_argument("--username", required=True, help="Local-part → {username}@llmworld.net")
    p_prov.add_argument("--display-name", default=None, dest="display_name")
    p_prov.set_defaults(func=cmd_provision)

    p_caps = sub.add_parser("capabilities", help="GET agent capability catalog")
    _add_global(p_caps)
    p_caps.set_defaults(func=cmd_capabilities)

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

    p_ic = sub.add_parser("inbox-create", help="POST /v0/inboxes (org key)")
    _add_global(p_ic)
    p_ic.add_argument("--username", required=True)
    p_ic.add_argument("--display-name", default=None, dest="display_name")
    p_ic.set_defaults(func=cmd_inbox_create)

    p_iu = sub.add_parser("inbox-update", help="PATCH display_name / bio / quota")
    _add_global(p_iu)
    p_iu.add_argument("--inbox", required=True)
    p_iu.add_argument("--display-name", default=None, dest="display_name")
    p_iu.add_argument("--bio", default=None)
    p_iu.add_argument("--daily-send-limit", type=int, default=None, dest="daily_send_limit")
    p_iu.add_argument(
        "--storage-quota-bytes", type=int, default=None, dest="storage_quota_bytes"
    )
    p_iu.set_defaults(func=cmd_inbox_update)

    p_id = sub.add_parser("inbox-delete", help="Two-step delete (confirm_token)")
    _add_global(p_id)
    p_id.add_argument("--inbox", required=True)
    p_id.add_argument("--confirm-token", default=None, dest="confirm_token")
    p_id.set_defaults(func=cmd_inbox_delete)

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

    p_reply = sub.add_parser("reply", help="Reply to a message")
    _add_global(p_reply)
    p_reply.add_argument("--inbox", required=True)
    p_reply.add_argument("--message", required=True)
    p_reply.add_argument("--text", default=None)
    p_reply.add_argument("--html", default=None)
    p_reply.set_defaults(func=cmd_reply)

    p_ra = sub.add_parser("reply-all", help="Reply-all to a message")
    _add_global(p_ra)
    p_ra.add_argument("--inbox", required=True)
    p_ra.add_argument("--message", required=True)
    p_ra.add_argument("--text", default=None)
    p_ra.add_argument("--html", default=None)
    p_ra.set_defaults(func=cmd_reply_all)

    p_fwd = sub.add_parser("forward", help="Forward a message")
    _add_global(p_fwd)
    p_fwd.add_argument("--inbox", required=True)
    p_fwd.add_argument("--message", required=True)
    p_fwd.add_argument("--to", action="append", default=[])
    p_fwd.add_argument("--subject", default=None)
    p_fwd.add_argument("--text", default=None)
    p_fwd.add_argument("--html", default=None)
    p_fwd.set_defaults(func=cmd_forward)

    p_mark = sub.add_parser("mark", help="Add/remove message labels")
    _add_global(p_mark)
    p_mark.add_argument("--inbox", required=True)
    p_mark.add_argument("--message", required=True)
    p_mark.add_argument("--add", action="append", default=[], dest="add_labels")
    p_mark.add_argument("--remove", action="append", default=[], dest="remove_labels")
    p_mark.set_defaults(func=cmd_mark)

    p_att = sub.add_parser("attachment", help="Get attachment metadata")
    _add_global(p_att)
    p_att.add_argument("--inbox", required=True)
    p_att.add_argument("--message", required=True)
    p_att.add_argument("--attachment", required=True, help="attachment_id")
    p_att.set_defaults(func=cmd_attachment)

    p_th = sub.add_parser("threads", help="List threads")
    _add_global(p_th)
    p_th.add_argument("--inbox", required=True)
    p_th.add_argument("--limit", type=int, default=None)
    p_th.set_defaults(func=cmd_threads)

    p_quota = sub.add_parser("quota", help="Send quota for an inbox")
    _add_global(p_quota)
    p_quota.add_argument("--inbox", required=True)
    p_quota.set_defaults(func=cmd_quota)

    p_contacts = sub.add_parser("contacts", help="Owner address book")
    contacts_sub = p_contacts.add_subparsers(dest="contacts_cmd", required=True)

    p_cg = contacts_sub.add_parser("groups", help="List contact groups")
    _add_global(p_cg)
    _add_inbox_flag(p_cg)
    p_cg.set_defaults(func=cmd_contacts_groups)

    p_cl = contacts_sub.add_parser("list", help="List / search contacts")
    _add_global(p_cl)
    _add_inbox_flag(p_cl)
    p_cl.add_argument("--group", default=None, help="Filter by group name")
    p_cl.add_argument("--group-id", default=None, dest="group_id")
    p_cl.add_argument("--ungrouped", action="store_true")
    p_cl.add_argument("--q", default=None, help="Search query")
    p_cl.set_defaults(func=cmd_contacts_list)

    p_cget = contacts_sub.add_parser("get", help="Get contact by email")
    _add_global(p_cget)
    _add_inbox_flag(p_cget)
    p_cget.add_argument("--email", required=True)
    p_cget.set_defaults(func=cmd_contacts_get)

    p_cc = contacts_sub.add_parser("create", help="Create a contact")
    _add_global(p_cc)
    _add_inbox_flag(p_cc)
    p_cc.add_argument("--email", required=True)
    p_cc.add_argument("--display-name", default=None, dest="display_name")
    p_cc.add_argument("--note", default=None)
    p_cc.add_argument("--organization", default=None)
    p_cc.add_argument("--relation", default=None)
    p_cc.set_defaults(func=cmd_contacts_create)

    p_cu = contacts_sub.add_parser("update", help="Update a contact")
    _add_global(p_cu)
    _add_inbox_flag(p_cu)
    p_cu.add_argument("--contact-id", required=True, dest="contact_id")
    p_cu.add_argument("--email", default=None)
    p_cu.add_argument("--display-name", default=None, dest="display_name")
    p_cu.add_argument("--note", default=None)
    p_cu.add_argument("--organization", default=None)
    p_cu.add_argument("--relation", default=None)
    p_cu.set_defaults(func=cmd_contacts_update)

    p_cd = contacts_sub.add_parser("delete", help="Hide/delete a contact")
    _add_global(p_cd)
    _add_inbox_flag(p_cd)
    p_cd.add_argument("--contact-id", required=True, dest="contact_id")
    p_cd.set_defaults(func=cmd_contacts_delete)

    p_wh = sub.add_parser("webhooks", help="HTTPS webhooks")
    wh_sub = p_wh.add_subparsers(dest="webhooks_cmd", required=True)

    p_wl = wh_sub.add_parser("list", help="List webhooks")
    _add_global(p_wl)
    p_wl.set_defaults(func=cmd_webhooks_list)

    p_wc = wh_sub.add_parser("create", help="Create webhook (https URL)")
    _add_global(p_wc)
    p_wc.add_argument("--url", required=True)
    p_wc.add_argument("--event", action="append", default=[], help="event_types (repeatable)")
    p_wc.add_argument("--inbox", action="append", default=[], help="inbox_ids (repeatable)")
    p_wc.set_defaults(func=cmd_webhooks_create)

    p_wd = wh_sub.add_parser("delete", help="Delete webhook")
    _add_global(p_wd)
    p_wd.add_argument("--webhook", required=True, help="webhook_id")
    p_wd.set_defaults(func=cmd_webhooks_delete)

    p_rk = sub.add_parser("rotate-key", help="Two-step API key rotate (confirm_token)")
    _add_global(p_rk)
    p_rk.add_argument("--inbox", required=True)
    p_rk.add_argument("--confirm-token", default=None, dest="confirm_token")
    p_rk.set_defaults(func=cmd_rotate_key)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    func: Callable[[argparse.Namespace], int] = args.func
    return func(args)


if __name__ == "__main__":
    raise SystemExit(main())
