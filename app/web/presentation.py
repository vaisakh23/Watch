from flask import render_template, request

from ..settings import settings


def human(n):
    n = float(n or 0)
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024 or u == "GB":
            return f"{n:.0f} {u}" if u in ("B", "KB") else f"{n:.1f} {u}"
        n /= 1024


def page(**kw):
    kw.setdefault("err", request.args.get("err"))
    kw.setdefault("chat", "")
    kw.setdefault("port", settings.port)
    template = {
        "login": "auth/login.html",
        "group_error": "library/group_error.html",
        "lib": "library/index.html",
        "show": "library/show.html",
    }.get(kw.pop("view"))
    if template is None:
        raise ValueError("Unknown page view")
    return render_template(template, **kw)
