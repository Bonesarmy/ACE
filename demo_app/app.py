"""DEMO ONLY: local demonstration application used to prove the framework works.

This is NOT the target application. Coverage against this app is demo coverage only.
"""

from __future__ import annotations

import math
import secrets
import threading
from dataclasses import dataclass, field
from typing import Any

from flask import Flask, Response, jsonify, redirect, render_template_string, request, session, url_for
from markupsafe import escape

USERS: dict[str, dict[str, Any]] = {
    "standard_user": {"password": "Demo-Pass-123", "role": "user"},
    "admin_user": {"password": "Admin-Pass-456", "role": "admin"},
    "locked_user": {"password": "Demo-Pass-123", "role": "user", "locked": True},
}


def is_valid_email(value: str) -> bool:
    if len(value) > 254 or value.count("@") != 1:
        return False
    if any(character.isspace() for character in value):
        return False
    local, domain = value.split("@")
    if not local or len(local) > 64 or not domain:
        return False
    labels = domain.split(".")
    return len(labels) >= 2 and all(labels) and ".." not in domain


BASE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{ title }} - Demo Shop</title>
<style>
body{font-family:Arial,Helvetica,sans-serif;margin:0;color:#1a1a1a;background:#fff}
header{background:#0b3d91;color:#fff;padding:12px 16px;display:flex;justify-content:space-between;align-items:center}
header a{color:#fff;margin-left:12px}
nav ul{list-style:none;margin:0;padding:0;display:flex}
main{padding:16px;max-width:960px;margin:auto}
.error{color:#a00000}.ok{color:#05640a}
label{display:block;margin-top:8px}input,textarea,select{font-size:16px;padding:6px;width:100%;max-width:400px;box-sizing:border-box}
button{margin-top:12px;font-size:16px;padding:8px 16px;background:#0b3d91;color:#fff;border:0}
.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
@media (max-width:600px){.grid{grid-template-columns:1fr} nav ul{flex-direction:column}}
.card{border:1px solid #ccc;padding:12px}
td{overflow-wrap:anywhere}
</style></head><body>
<header><span data-testid="brand">Demo Shop (DEMO APP)</span>
<nav aria-label="Main"><ul>
<li><a href="/">Home</a></li><li><a href="/contact">Contact</a></li>
{% if user %}<li><a href="/dashboard">Dashboard</a></li><li><a href="/logout">Log out</a></li>
{% else %}<li><a href="/login">Log in</a></li>{% endif %}</ul></nav></header>
<main>{{ body|safe }}</main></body></html>"""


def page(title: str, body: str, status: int = 200) -> tuple[str, int]:
    return render_template_string(BASE, title=title, body=body, user=session.get("user")), status


@dataclass
class Store:
    items: dict[int, dict[str, Any]] = field(default_factory=dict)
    next_id: int = 1
    tokens: dict[str, str] = field(default_factory=dict)
    lock: threading.Lock = field(default_factory=threading.Lock)


def create_app(https: bool = False) -> Flask:
    app = Flask(__name__)
    app.secret_key = secrets.token_hex(16)
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=https)
    store = Store()
    for name, price in [("Widget", 9.99), ("Gadget", 24.5), ("Gizmo", 3.0)]:
        store.items[store.next_id] = {"id": store.next_id, "name": name, "price": price, "owner": "seed"}
        store.next_id += 1

    @app.after_request
    def headers(resp: Response) -> Response:
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'"
        resp.headers["Referrer-Policy"] = "same-origin"
        if https:
            resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return resp

    @app.get("/")
    def home() -> Any:
        cards = "".join(
            f'<div class="card" data-testid="product-card"><h2>{escape(i["name"])}</h2><p>&pound;{i["price"]:.2f}</p></div>'
            for i in list(store.items.values())[:3]
        )
        return page(
            "Home", f'<h1>Welcome to Demo Shop</h1><section class="grid" aria-label="Products">{cards}</section>'
        )

    @app.route("/login", methods=["GET", "POST"])
    def login() -> Any:
        error = ""
        if request.method == "POST":
            u = request.form.get("username", "").strip()
            p = request.form.get("password", "")
            rec = USERS.get(u)
            if not u or not p:
                error = "Username and password are required."
            elif rec is None or rec["password"] != p:
                error = "Invalid username or password."
            elif rec.get("locked"):
                error = "This account is locked."
            else:
                session.clear()
                session["user"] = u
                session["role"] = rec["role"]
                return redirect(url_for("dashboard"))
        err = f'<p role="alert" class="error">{error}</p>' if error else ""
        body = f"""<h1>Log in</h1>{err}<form method="post" novalidate>
<label for="username">Username</label><input id="username" name="username" autocomplete="username">
<label for="password">Password</label><input id="password" name="password" type="password" autocomplete="current-password">
<button type="submit">Log in</button></form>"""
        return page("Log in", body, 401 if error else 200)

    @app.get("/logout")
    def logout() -> Any:
        session.clear()
        return redirect(url_for("login"))

    @app.get("/dashboard")
    def dashboard() -> Any:
        if "user" not in session:
            return redirect(url_for("login"))
        admin = '<p><a href="/admin">Admin panel</a></p>' if session.get("role") == "admin" else ""
        return page("Dashboard", f'<h1>Dashboard</h1><p data-testid="welcome">Welcome, {session["user"]}</p>{admin}')

    @app.get("/admin")
    def admin() -> Any:
        if "user" not in session:
            return redirect(url_for("login"))
        if session.get("role") != "admin":
            return page("Forbidden", '<h1>Forbidden</h1><p role="alert">You do not have access.</p>', 403)
        return page("Admin", "<h1>Admin panel</h1>")

    @app.route("/contact", methods=["GET", "POST"])
    def contact() -> Any:
        errors: dict[str, str] = {}
        vals = {k: request.form.get(k, "").strip() for k in ("name", "email", "message", "topic")}
        if request.method == "POST":
            if not vals["name"]:
                errors["name"] = "Name is required."
            elif len(vals["name"]) > 50:
                errors["name"] = "Name must be 50 characters or fewer."
            if not is_valid_email(vals["email"]):
                errors["email"] = "Enter a valid email address."
            if len(vals["message"]) < 10:
                errors["message"] = "Message must be at least 10 characters."
            if vals["topic"] not in ("sales", "support", "other"):
                errors["topic"] = "Choose a topic."
            if not errors:
                ref = "REF-" + secrets.token_hex(4).upper()
                return page(
                    "Thanks",
                    f'<h1>Thank you</h1><p role="status" class="ok">Message received. Reference <strong data-testid="ref">{ref}</strong></p>',
                )

        def field_err(k: str) -> str:
            return f'<span id="{k}-error" class="error">{errors[k]}</span>' if k in errors else ""

        first_invalid = next((k for k in ("name", "email", "topic", "message") if k in errors), None)

        def desc(k: str) -> str:
            if k not in errors:
                return ""
            focus = " autofocus" if k == first_invalid else ""  # DEF-007: move focus to first invalid field
            return f' aria-invalid="true" aria-describedby="{k}-error"{focus}'

        opts = "".join(
            f'<option value="{v}"{" selected" if vals["topic"] == v else ""}>{t}</option>'
            for v, t in [("", "Select..."), ("sales", "Sales"), ("support", "Support"), ("other", "Other")]
        )
        summary = '<p role="alert" class="error">Please fix the errors below.</p>' if errors else ""
        body = f"""<h1>Contact us</h1>{summary}<form method="post" novalidate>
<label for="name">Name</label><input id="name" name="name" value="{escape(vals["name"])}"{desc("name")}>{field_err("name")}
<label for="email">Email</label><input id="email" name="email" type="email" value="{escape(vals["email"])}"{desc("email")}>{field_err("email")}
<label for="topic">Topic</label><select id="topic" name="topic"{desc("topic")}>{opts}</select>{field_err("topic")}
<label for="message">Message</label><textarea id="message" name="message"{desc("message")}>{escape(vals["message"])}</textarea>{field_err("message")}
<button type="submit">Send</button></form>"""
        return page("Contact", body, 422 if errors else 200)

    # ---------------- JSON API ----------------
    def auth_user() -> str | None:
        h = request.headers.get("Authorization", "")
        if h.startswith("Bearer "):
            return store.tokens.get(h[7:])
        return None

    @app.get("/api/health")
    def health() -> Any:
        return jsonify(status="ok")

    @app.post("/api/auth/token")
    def token() -> Any:
        data = request.get_json(silent=True) or {}
        rec = USERS.get(str(data.get("username", "")))
        if rec is None or rec["password"] != data.get("password") or rec.get("locked"):
            return jsonify(error="invalid_credentials"), 401
        t = secrets.token_urlsafe(24)
        store.tokens[t] = str(data["username"])
        return jsonify(token=t, token_type="Bearer")

    @app.get("/api/items")
    def list_items() -> Any:
        try:
            pg = int(request.args.get("page", "1"))
            size = int(request.args.get("page_size", "10"))
        except ValueError:
            return jsonify(error="invalid_pagination"), 400
        if pg < 1 or not 1 <= size <= 100:
            return jsonify(error="invalid_pagination"), 400
        with store.lock:
            all_items = sorted(store.items.values(), key=lambda i: i["id"])
        start = (pg - 1) * size
        return jsonify(items=all_items[start : start + size], page=pg, page_size=size, total=len(all_items))

    @app.get("/api/items/<int:item_id>")
    def get_item(item_id: int) -> Any:
        item = store.items.get(item_id)
        return (jsonify(item), 200) if item else (jsonify(error="not_found"), 404)

    def validate(data: dict[str, Any]) -> str | None:
        name, price = data.get("name"), data.get("price")
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 100:
            return "name must be a string of 1-100 characters"
        if (
            isinstance(price, bool)
            or not isinstance(price, (int, float))
            or not math.isfinite(price)
            or price < 0
            or price > 1_000_000
        ):
            return "price must be a number between 0 and 1000000"
        return None

    @app.post("/api/items")
    def create_item() -> Any:
        user = auth_user()
        if not user:
            return jsonify(error="unauthorized"), 401
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(error="invalid_json"), 400
        if err := validate(data):
            return jsonify(error="validation_error", detail=err), 422
        with store.lock:
            iid = store.next_id
            store.next_id += 1
            item = {"id": iid, "name": data["name"].strip(), "price": float(data["price"]) + 0.0, "owner": user}
            store.items[iid] = item
        return jsonify(item), 201, {"Location": f"/api/items/{iid}"}

    @app.delete("/api/items/<int:item_id>")
    def delete_item(item_id: int) -> Any:
        user = auth_user()
        if not user:
            return jsonify(error="unauthorized"), 401
        item = store.items.get(item_id)
        if not item:
            return jsonify(error="not_found"), 404
        if item["owner"] != user and USERS[user]["role"] != "admin":
            return jsonify(error="forbidden"), 403
        with store.lock:
            store.items.pop(item_id, None)
        return "", 204

    @app.get("/catalogue")
    def catalogue() -> Any:
        """UI view rendered from the API data (integration point)."""
        raw_q = request.args.get("q", "")
        q = raw_q.lower()
        rows = "".join(
            f"<tr><td>{i['id']}</td><td>{escape(i['name'])}</td><td>{i['price']:.2f}</td></tr>"
            for i in sorted(store.items.values(), key=lambda i: i["id"])
            if q in i["name"].lower()
        )

        body = f"""<h1>Catalogue</h1><form role="search"><label for="q">Search items</label>
<input id="q" name="q" value="{escape(raw_q)}"><button type="submit">Search</button></form>
<table aria-label="Items"><thead><tr><th scope="col">ID</th><th scope="col">Name</th><th scope="col">Price</th></tr></thead><tbody>{rows}</tbody></table>
<p data-testid="count">{rows.count("<tr>")} result(s)</p>"""
        return page("Catalogue", body)

    @app.get("/openapi.json")
    def openapi() -> Any:
        return jsonify(
            openapi="3.0.3",
            info={"title": "Demo Shop API (DEMO)", "version": "1.0.0"},
            paths={
                "/api/health": {"get": {}},
                "/api/auth/token": {"post": {}},
                "/api/items": {"get": {}, "post": {}},
                "/api/items/{id}": {"get": {}, "delete": {}},
            },
        )

    return app


if __name__ == "__main__":
    create_app().run(port=5000)
