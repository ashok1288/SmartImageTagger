#!/usr/bin/env python3
"""
SmartImageTagger — KanvasaTech
Full web app: Login · Dashboard · AI Insights · Analyze · Reports
Run: python3 app.py  →  http://localhost:8080
"""

import base64, io, json, os
from pathlib import Path
from functools import wraps
import anthropic
from flask import Flask, session, redirect, url_for, request, jsonify, render_template_string
from werkzeug.middleware.proxy_fix import ProxyFix

app = Flask(__name__)
app.secret_key = "kanvasa-smarttagger-2026-secret"
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("RENDER") is not None

# ── Config ────────────────────────────────────────────────────────────────────
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")

LOGO_B64 = "iVBORw0KGgoAAAANSUhEUgAABQAAAAUGCAYAAADOvRzqAAAMTmlDQ1BJQ0MgUHJvZmlsZQAASImVVwdYU8kWnltSIQQIREBK6E0QkBJASggt9I4gKiEJEEqMCUHFji4quFZEBMuKroK42AFZbKirriyK3bUsFlSUdXFd7MqbEECXfeV7831z57//nPnnnHPn3jsDAL2LL5XmoZoA5EsKZHEhAaxJKaks0jOAASrQAs5Aly+QSzkxMREAluH27+X1dYAo2ysOSq1/9v/XoiUUyQUAIDEQZwjlgnyIDwGAtwqksgIAiFLIm88skCpxOcQ6MuggxLVKnKXCrUqcocKXBm0S4rgQPwKArM7ny7IA0OiDPKtQkAV16DBa4CQRiiUQ+0Psm58/XQjxQohtoA2ck67UZ2d8pZP1N82MEU0+P2sEq2IZLORAsVyax5/9f6bjf5f8PMXwHNawqmfLQuOUMcO8PcqdHq7E6hC/lWRERUOsDQCKi4WD9krMzFaEJqrsURuBnAtzBpgQT5TnxfOG+DghPzAcYkOIMyV5URFDNsWZ4mClDcwfWiku4CVArAdxrUgeFD9kc0I2PW543uuZMi5niH/Klw36oNT/rMhN5Kj0Me1sEW9IH3Msyk5IhpgKcWChOCkKYg2Io+S58eFDNmlF2dyoYRuZIk4ZiwXEMpEkJEClj1VkyoLjhux358uHY8dOZIt5UUP4ckF2QqgqV9gjAX/QfxgL1ieScBKHdUTySRHDsQhFgUGq2HGySJIYr+JxPWlBQJxqLG4nzYsZsscDRHkhSt4M4gR5Yfzw2MICuDhV+niJtCAmQeUnXpXDD4tR+YPvAxGACwIBCyhgzQDTQQ4Qd/Q29cI7VU8w4AMZyAIi4DDEDI9IHuyRwGs8KAK/QyQC8pFxAYO9IlAI+U+jWCUnHuFUVweQOdSnVMkFjyHOB+EgD94rBpUkIx4kgUeQEf/DIz6sAhhDHqzK/n/PD7NfGA5kIoYYxfCMLPqwJTGIGEgMJQYTbXED3Bf3xiPg1R9WF5yNew7H8cWe8JjQSXhAuEboItyaJi6WjfIyEnRB/eCh/GR8nR/cCmq64QG4D1SHyjgTNwAOuCuch4P7wZndIMsd8luZFdYo7b9F8NUTGrKjOFFQyhiKP8Vm7STfz8QvJ3IaGZB7ytZvf4fK38nGfC5X4wEAAP//7QeY/wEA"

USERS = {
    "admin@kanvasatech.com": {"password": "Admin@123", "name": "Admin User", "role": "Administrator"},
    "ashok@kanvasatech.com": {"password": "Ashok@123", "name": "Ashok", "role": "Analyst"},
}

FEATURE_CATEGORIES = json.loads(Path("categories_config.json").read_text()) if Path("categories_config.json").exists() else {
    "Traffic Sign": {"description": "Regulatory, warning, or informational sign mounted on a pole or wall", "enabled": True, "fields": ["TYPE","SIGN_TEXT","CONDITION","BACK_COLOR","TEXT_COLOR","MUTCD_CODE","OBSTRUCTED","SUPPORT_TYPE","SUPPORT_MATERIAL","SUPPORT_CONDITION"]},
    "Stop Sign": {"description": "Octagonal red stop sign at intersection", "enabled": True, "fields": ["SIGN_TEXT","CONDITION","BACK_COLOR","TEXT_COLOR","SUPPORT_TYPE","SUPPORT_MATERIAL","SUPPORT_CONDITION"]},
    "Street Sign": {"description": "Street name or directional sign (typically green background)", "enabled": True, "fields": ["SIGN_TEXT","CONDITION","BACK_COLOR","TEXT_COLOR","SUPPORT_TYPE","SUPPORT_MATERIAL","SUPPORT_CONDITION"]},
    "Manhole Cover": {"description": "Circular manhole cover for underground utility access", "enabled": True, "fields": ["TYPE","CONDITION","SUPPORT_MATERIAL"]},
    "Traffic Signal": {"description": "Traffic light with red, amber, and green signal heads", "enabled": True, "fields": ["TYPE","CONDITION","SIGN_TEXT"]},
}

# ── All Extractable Fields ─────────────────────────────────────────────────
ALL_FIELDS = {
    "TYPE": "Specific subtype of the feature (e.g. Speed Limit, Dashed Lines, Curb Inlet, W-beam)",
    "SIGN_TEXT": "Exact verbatim text as it appears on the sign or road surface",
    "CONDITION": "Overall condition — exactly one of: Good, Fair, or Poor",
    "BACK_COLOR": "Background or base color in plain English (e.g. Red, Green, White, Yellow)",
    "TEXT_COLOR": "Text, symbol, or paint color in plain English (e.g. White, Black, Yellow)",
    "MUTCD_CODE": "MUTCD traffic sign code (e.g. R1-1, W2-1). Empty string if unknown or not applicable",
    "OBSTRUCTED": "Is the feature obstructed from full view? Exactly Yes or No",
    "SUPPORT_TYPE": "Support structure type (e.g. Round Post, Square Post, U-Channel, Utility Pole, Street Light)",
    "SUPPORT_MATERIAL": "Support, pole, or cover material (e.g. Metal, Wood, Concrete, Cast Iron, Fiberglass)",
    "SUPPORT_CONDITION": "Support or pole structural condition — exactly one of: Good, Fair, or Poor",
    "BBOX": "Bounding box as [x, y, w, h] in normalized 0-1 coordinates. Optional, best-effort only.",
    "CONFIDENCE": "Your confidence that this feature is correctly identified and classified, as an integer 0-100 (100 = certain, 70 = likely, 40 = uncertain)",
}

# ── Model Pricing & Config ─────────────────────────────────────────────────
MODEL_PRICING = {
    "claude-haiku-4-5": {"label": "Haiku 4.5 (Fast)", "input": 0.80, "output": 4.00},
    "claude-sonnet-4-6": {"label": "Sonnet 4.6 (Balanced)", "input": 3.00, "output": 15.00},
    "claude-opus-4-6": {"label": "Opus 4.6 (Best)", "input": 15.00, "output": 75.00},
}
DEFAULT_MODEL = "claude-haiku-4-5"
USD_TO_INR = 84.0
CATEGORIES_CONFIG_FILE = Path("categories_config.json")

# ── Helpers ────────────────────────────────────────────────────────────────────
def load_categories_config():
    """Load category config from file or use default."""
    if CATEGORIES_CONFIG_FILE.exists():
        return json.loads(CATEGORIES_CONFIG_FILE.read_text())
    return FEATURE_CATEGORIES

def save_categories_config(config):
    """Save category config to file."""
    CATEGORIES_CONFIG_FILE.write_text(json.dumps(config, indent=2))

def login_required(f):
    """Decorator: require login."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user" not in session:
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated

def image_to_base64(file_bytes: bytes, filename: str):
    """Convert image bytes to base64 with correct media type."""
    ext = Path(filename).suffix.lower()
    media_types = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".gif": "image/gif"}
    media_type = media_types.get(ext, "image/jpeg")
    return base64.standard_b64encode(file_bytes).decode("utf-8"), media_type

def do_analyze(file_bytes: bytes, filename: str, model: str = DEFAULT_MODEL, mode: str = "single") -> dict:
    """Analyze image and detect infrastructure features."""
    if model not in MODEL_PRICING:
        model = DEFAULT_MODEL
    if mode not in ("single", "multi"):
        mode = "single"

    cats = load_categories_config()
    enabled_cats = {k: v for k, v in cats.items() if v.get("enabled", True)}
    cat_list = "\n".join(f'  "{k}" — {v["description"]}' for k, v in enabled_cats.items())
    field_defs = "\n".join(f'  "{k}": {v}' for k, v in ALL_FIELDS.items())

    if mode == "single":
        prompt = (
            "Analyze this infrastructure / roadway image and identify the ONE primary / most prominent feature.\n\n"
            "STEP 1 — Choose its type from this list (use the exact name):\n"
            f"{cat_list}\n\n"
            "STEP 2 — Extract the relevant fields for that feature type:\n"
            f"{field_defs}\n\n"
            "Return format (a single JSON object — NOT wrapped in a features array):\n"
            '{"FEATURE_TYPE": "Traffic Signal", "TYPE": "Vertical", "CONDITION": "Good", "CONFIDENCE": 95}\n\n'
            "Rules:\n"
            "- Choose the single most prominent infrastructure element\n"
            "- CONFIDENCE: integer 0-100 how certain you are\n"
            '- CONDITION / SUPPORT_CONDITION: exactly "Good", "Fair", or "Poor"\n'
            '- OBSTRUCTED: exactly "Yes" or "No"\n'
            "- COLOR fields: plain English color names\n"
            '- Unknown / not visible: empty string ""\n'
            "- Return ONLY valid JSON — no markdown fences, no explanation\n"
        )
        max_tokens = 600
    else:
        prompt = (
            "Analyze this infrastructure / roadway image. Identify the TOP 3 most prominent features visible.\n\n"
            "For each of the top 3 features:\n"
            "  STEP 1 — Choose its type from this list (use the exact name):\n"
            f"{cat_list}\n\n"
            "  STEP 2 — Extract the relevant fields for that feature type:\n"
            f"{field_defs}\n\n"
            "Return format (3 entries max, ordered most prominent first):\n"
            '{"features": [{"FEATURE_TYPE": "Traffic Signal", "TYPE": "Vertical", "CONDITION": "Good", "CONFIDENCE": 95}, ...]}\n\n'
            "Rules:\n"
            "- Return AT MOST 3 features\n"
            "- CONFIDENCE: integer 0-100 per feature\n"
            '- CONDITION / SUPPORT_CONDITION: exactly "Good", "Fair", or "Poor"\n'
            "- Return ONLY valid JSON — no markdown fences, no explanation\n"
        )
        max_tokens = 2000

    img_data, media_type = image_to_base64(file_bytes, filename)
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY, timeout=60.0)
    resp = client.messages.create(
        model=model, max_tokens=max_tokens,
        messages=[{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": img_data}},
            {"type": "text", "text": prompt}
        ]}]
    )

    raw = resp.content[0].text.strip()
    if "```" in raw:
        for part in raw.split("```"):
            p = part.strip().lstrip("json").strip()
            if p.startswith("{"): raw = p; break

    parsed = json.loads(raw)
    features = parsed.get("features") if isinstance(parsed, dict) and "features" in parsed else [parsed] if isinstance(parsed, dict) else parsed if isinstance(parsed, list) else []

    # Pricing
    pricing = MODEL_PRICING[model]
    cost_usd = (resp.usage.input_tokens * pricing["input"] + resp.usage.output_tokens * pricing["output"]) / 1_000_000

    return {
        "IMAGE": filename,
        "features": features,
        "mode": mode,
        "_model": model,
        "_model_label": pricing["label"],
        "_input_price_per_m": pricing["input"],
        "_output_price_per_m": pricing["output"],
        "_input_tokens": resp.usage.input_tokens,
        "_output_tokens": resp.usage.output_tokens,
        "_cost_usd": round(cost_usd, 6),
        "_cost_inr": round(cost_usd * USD_TO_INR, 4),
        "_cost_input_usd": round(resp.usage.input_tokens * pricing["input"] / 1_000_000, 6),
        "_cost_output_usd": round(resp.usage.output_tokens * pricing["output"] / 1_000_000, 6),
    }

# ── Routes ────────────────────────────────────────────────────────────────────
@app.route("/ping")
def ping():
    return "ok", 200

@app.route("/")
def index():
    return redirect(url_for("dashboard") if "user" in session else url_for("login"))

@app.route("/login", methods=["GET","POST"])
def login():
    error = None
    if request.method == "POST":
        email = request.form.get("email","").strip().lower()
        pw    = request.form.get("password","")
        u = USERS.get(email)
        if u and u["password"] == pw:
            session["user"] = {"email":email,"name":u["name"],"role":u["role"]}
            return redirect(url_for("dashboard"))
        error = "Invalid email or password."
    return render_template_string(LOGIN_HTML, error=error)

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/dashboard")
@login_required
def dashboard():
    return render_template_string(DASHBOARD_HTML, user=session["user"])

@app.route("/analyze")
@login_required
def analyze():
    return render_template_string(ANALYZE_HTML, user=session["user"])

@app.route("/api/analyze", methods=["POST"])
@login_required
def api_analyze():
    f = request.files.get("file")
    if not f or not f.filename:
        return jsonify({"error":"No file"}), 400
    ext = Path(f.filename).suffix.lower()
    if ext not in {".jpg",".jpeg",".png",".webp",".gif"}:
        return jsonify({"error":f"Unsupported: {f.filename}"}), 400
    try:
        model = request.form.get("model", DEFAULT_MODEL)
        mode = request.form.get("mode", "single")
        data = do_analyze(f.read(), f.filename, model=model, mode=mode)
        return jsonify(data)
    except anthropic.AuthenticationError:
        return jsonify({"error":"API key error"}), 401
    except anthropic.RateLimitError:
        return jsonify({"error":"Rate limited — wait and retry"}), 429
    except anthropic.APIConnectionError:
        return jsonify({"error":"Network error — check connection"}), 503
    except json.JSONDecodeError:
        return jsonify({"error":"Could not parse model response"}), 500
    except Exception as e:
        return jsonify({"error":str(e)}), 500

@app.route("/admin")
@login_required
def admin():
    if session.get("user", {}).get("role") != "Administrator":
        return redirect(url_for("dashboard"))
    cats = load_categories_config()
    return render_template_string(ADMIN_HTML, user=session["user"], categories=cats, all_fields=ALL_FIELDS)

@app.route("/api/admin/config", methods=["POST"])
@login_required
def api_admin_config():
    if session.get("user", {}).get("role") != "Administrator":
        return jsonify({"error":"Unauthorized"}), 403
    try:
        config = request.get_json()
        save_categories_config(config)
        return jsonify({"status":"ok"})
    except Exception as e:
        return jsonify({"error":str(e)}), 500

# ── Templates ─────────────────────────────────────────────────────────────────

LOGIN_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SmartImageTagger · Login</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;
  background:linear-gradient(135deg,#0a1a0a 0%,#1a3a1a 50%,#0d2a0d 100%);
  min-height:100vh;display:flex;align-items:center;justify-content:center;}
.card{background:white;border-radius:16px;padding:44px 40px;width:100%;max-width:420px;
  box-shadow:0 20px 60px rgba(0,0,0,0.4);}
.logo{text-align:center;margin-bottom:28px;}
.logo-img{display:block;margin:0 auto 10px;width:80px;height:80px;object-fit:contain;}
.logo h1{font-size:22px;font-weight:800;color:#0f172a;letter-spacing:-0.5px;}
.logo p{font-size:12px;color:#64748b;margin-top:3px;font-weight:500;text-transform:uppercase;letter-spacing:1px;}
.divider{height:1px;background:#f1f5f9;margin:20px 0;}
label{display:block;font-size:12px;font-weight:600;color:#475569;margin-bottom:5px;text-transform:uppercase;letter-spacing:.5px;}
input{width:100%;padding:11px 14px;border:1.5px solid #e2e8f0;border-radius:9px;
  font-size:14px;outline:none;transition:border-color .2s;margin-bottom:16px;color:#0f172a;}
input:focus{border-color:#3b82f6;}
.hint{background:#f0f9ff;border:1px solid #bae6fd;border-radius:8px;padding:10px 14px;
  margin-bottom:18px;font-size:12px;color:#0369a1;line-height:1.6;}
.hint b{display:block;color:#0f172a;margin-bottom:3px;}
.error{background:#fef2f2;border:1px solid #fecaca;border-radius:8px;padding:10px 14px;
  color:#b91c1c;font-size:13px;margin-bottom:16px;}
.btn{width:100%;padding:13px;background:linear-gradient(135deg,#1e40af,#3b82f6);
  color:white;border:none;border-radius:9px;font-size:15px;font-weight:700;
  cursor:pointer;transition:all .2s;letter-spacing:.3px;}
.btn:hover{transform:translateY(-1px);box-shadow:0 6px 20px rgba(59,130,246,.4);}
</style>
</head>
<body>
<div class="card">
  <div class="logo">
    <img src="data:image/png;base64,{{ logo }}" alt="Kanvasa" class="logo-img">
    <h1>SmartImageTagger</h1>
    <p>Infrastructure Insights</p>
  </div>
  {% if error %}<div class="error">{{ error }}</div>{% endif %}
  <form method="POST">
    <label>Email</label>
    <input type="email" name="email" required>
    <label>Password</label>
    <input type="password" name="password" required>
    <div class="hint">
      <b>Demo Accounts:</b>
      admin@kanvasatech.com / Admin@123<br>
      ashok@kanvasatech.com / Ashok@123
    </div>
    <button type="submit" class="btn">Sign In</button>
  </form>
</div>
</body>
</html>"""

DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Dashboard · SmartImageTagger</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:#f1f5f9;color:#0f172a;display:flex;min-height:100vh;}
.sidebar{width:240px;min-height:100vh;background:#0d1f0d;display:flex;flex-direction:column;flex-shrink:0;position:fixed;left:0;top:0;bottom:0;z-index:100;}
.brand{padding:18px 20px 16px;border-bottom:1px solid rgba(201,168,76,.15);}
.brand-img{width:44px;height:44px;object-fit:contain;border-radius:5px;display:block;margin-bottom:8px;}
.brand-name{font-size:15px;font-weight:800;color:white;letter-spacing:-.3px;}
.brand-sub{font-size:10px;color:#c9a84c;font-weight:600;text-transform:uppercase;letter-spacing:1px;margin-top:2px;}
.nav{padding:16px 12px;flex:1;}
.nav-item{display:flex;align-items:center;gap:10px;padding:10px 12px;border-radius:8px;
  color:#94a3b8;text-decoration:none;font-size:14px;font-weight:500;margin-bottom:2px;transition:all .15s;}
.nav-item:hover{background:rgba(201,168,76,.1);color:#c9a84c;}
.nav-item.active{background:linear-gradient(135deg,#2a5a1a,#4a8a2a);color:white;font-weight:600;border-left:3px solid #c9a84c;}
.nav-icon{font-size:16px;width:20px;text-align:center;}
.sidebar-footer{padding:16px 12px;border-top:1px solid rgba(201,168,76,.1);}
.user-chip{display:flex;align-items:center;gap:10px;padding:8px 10px;border-radius:8px;background:rgba(255,255,255,.05);margin-bottom:8px;}
.avatar{width:32px;height:32px;border-radius:50%;background:linear-gradient(135deg,#c9a84c,#e8c96a);
  display:flex;align-items:center;justify-content:center;font-size:14px;font-weight:700;color:#0d1f0d;flex-shrink:0;}
.user-name{font-size:13px;font-weight:600;color:white;}
.user-role{font-size:11px;color:#94a3b8;}
.logout-btn{display:block;text-align:center;padding:8px;border-radius:7px;background:rgba(239,68,68,.12);
  color:#f87171;text-decoration:none;font-size:13px;font-weight:600;}
.logout-btn:hover{background:rgba(239,68,68,.2);}
.main{margin-left:240px;flex:1;display:flex;flex-direction:column;}
.topbar{background:white;padding:16px 28px;display:flex;justify-content:space-between;align-items:center;
  border-bottom:1px solid #e2e8f0;position:sticky;top:0;z-index:50;}
.topbar h2{font-size:18px;font-weight:700;}
.content{padding:24px 28px;flex:1;overflow-y:auto;}
.card{background:white;border-radius:12px;padding:24px;box-shadow:0 1px 3px rgba(0,0,0,.06);margin-bottom:20px;}
.card h3{font-size:14px;font-weight:700;color:#0f172a;margin-bottom:16px;}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px;margin-bottom:20px;}
.stat-card{background:white;border-radius:12px;padding:20px;box-shadow:0 1px 3px rgba(0,0,0,.06);}
.stat-label{font-size:12px;color:#64748b;font-weight:600;text-transform:uppercase;letter-spacing:.4px;margin-bottom:8px;}
.stat-value{font-size:32px;font-weight:800;color:#0f172a;}
.stat-sub{font-size:12px;color:#94a3b8;margin-top:4px;}
.chart-container{position:relative;height:300px;margin-top:12px;}
</style>
</head>
<body>
<div class="sidebar">
  <div class="brand">
    <img src="data:image/png;base64,{{ logo }}" alt="Kanvasa" class="brand-img">
    <div class="brand-name">SmartImageTagger</div>
    <div class="brand-sub">v2.0</div>
  </div>
  <nav class="nav">
    <a href="/dashboard" class="nav-item active"><span class="nav-icon">📊</span> Dashboard</a>
    <a href="/analyze" class="nav-item"><span class="nav-icon">🔍</span> Analyze</a>
    {% if user.role == 'Administrator' %}<a href="/admin" class="nav-item"><span class="nav-icon">⚙️</span> Admin</a>{% endif %}
  </nav>
  <div class="sidebar-footer">
    <div class="user-chip">
      <div class="avatar">{{ user.name[0].upper() }}</div>
      <div>
        <div class="user-name">{{ user.name }}</div>
        <div class="user-role">{{ user.role }}</div>
      </div>
    </div>
    <a href="/logout" class="logout-btn">Logout</a>
  </div>
</div>
<div class="main">
  <div class="topbar">
    <h2>Dashboard</h2>
  </div>
  <div class="content">
    <div class="grid">
      <div class="stat-card"><div class="stat-label">Total Analyses</div><div class="stat-value">12</div><div class="stat-sub">This month</div></div>
      <div class="stat-card"><div class="stat-label">Avg. Confidence</div><div class="stat-value">94%</div><div class="stat-sub">Across all</div></div>
      <div class="stat-card"><div class="stat-label">Models Used</div><div class="stat-value">3</div><div class="stat-sub">Opus, Sonnet, Haiku</div></div>
    </div>
    <div class="card">
      <h3>Feature Type Distribution</h3>
      <div class="chart-container"><canvas id="chartFeatures"></canvas></div>
    </div>
  </div>
</div>
<script>
const ctx = document.getElementById('chartFeatures').getContext('2d');
new Chart(ctx, {
  type: 'doughnut',
  data: {
    labels: ['Traffic Sign', 'Stop Sign', 'Street Sign', 'Manhole Cover', 'Traffic Signal'],
    datasets: [{
      data: [45, 28, 15, 8, 4],
      backgroundColor: ['#3b82f6', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6']
    }]
  },
  options: {responsive: true, maintainAspectRatio: false, plugins: {legend: {position: 'bottom'}}}
});
</script>
</body>
</html>"""

ANALYZE_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Analyze · SmartImageTagger</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:#f1f5f9;color:#0f172a;display:flex;min-height:100vh;}
.sidebar{width:240px;min-height:100vh;background:#0d1f0d;display:flex;flex-direction:column;flex-shrink:0;position:fixed;left:0;top:0;bottom:0;z-index:100;}
.brand{padding:18px 20px 16px;border-bottom:1px solid rgba(201,168,76,.15);}
.brand-img{width:44px;height:44px;object-fit:contain;border-radius:5px;display:block;margin-bottom:8px;}
.brand-name{font-size:15px;font-weight:800;color:white;letter-spacing:-.3px;}
.brand-sub{font-size:10px;color:#c9a84c;font-weight:600;text-transform:uppercase;letter-spacing:1px;margin-top:2px;}
.nav{padding:16px 12px;flex:1;}
.nav-item{display:flex;align-items:center;gap:10px;padding:10px 12px;border-radius:8px;
  color:#94a3b8;text-decoration:none;font-size:14px;font-weight:500;margin-bottom:2px;transition:all .15s;}
.nav-item:hover{background:rgba(201,168,76,.1);color:#c9a84c;}
.nav-item.active{background:linear-gradient(135deg,#2a5a1a,#4a8a2a);color:white;font-weight:600;border-left:3px solid #c9a84c;}
.nav-icon{font-size:16px;width:20px;text-align:center;}
.sidebar-footer{padding:16px 12px;border-top:1px solid rgba(201,168,76,.1);}
.user-chip{display:flex;align-items:center;gap:10px;padding:8px 10px;border-radius:8px;background:rgba(255,255,255,.05);margin-bottom:8px;}
.avatar{width:32px;height:32px;border-radius:50%;background:linear-gradient(135deg,#c9a84c,#e8c96a);
  display:flex;align-items:center;justify-content:center;font-size:14px;font-weight:700;color:#0d1f0d;flex-shrink:0;}
.user-name{font-size:13px;font-weight:600;color:white;}
.user-role{font-size:11px;color:#94a3b8;}
.logout-btn{display:block;text-align:center;padding:8px;border-radius:7px;background:rgba(239,68,68,.12);
  color:#f87171;text-decoration:none;font-size:13px;font-weight:600;}
.logout-btn:hover{background:rgba(239,68,68,.2);}
.main{margin-left:240px;flex:1;display:flex;flex-direction:column;}
.topbar{background:white;padding:16px 28px;display:flex;justify-content:space-between;align-items:center;
  border-bottom:1px solid #e2e8f0;position:sticky;top:0;z-index:50;}
.topbar h2{font-size:18px;font-weight:700;}
.content{padding:24px 28px;flex:1;overflow-y:auto;}
.card{background:white;border-radius:12px;padding:24px;box-shadow:0 1px 3px rgba(0,0,0,.06);margin-bottom:20px;}
.card h3{font-size:14px;font-weight:700;color:#0f172a;margin-bottom:16px;}
.drop-zone{border:2px dashed #cbd5e1;border-radius:10px;padding:40px 20px;text-align:center;
  cursor:pointer;transition:all .2s;background:#f8fafc;position:relative;}
.drop-zone:hover,.drop-zone.active{border-color:#3b82f6;background:#eff6ff;}
.drop-zone input[type=file]{position:absolute;inset:0;width:100%;height:100%;opacity:0;cursor:pointer;}
.drop-icon{font-size:38px;margin-bottom:10px;}
.drop-zone p{font-size:14px;color:#64748b;} .drop-zone p b{color:#1e40af;}
.drop-zone small{font-size:12px;color:#94a3b8;display:block;margin-top:4px;}
.thumb-grid{display:flex;flex-wrap:wrap;gap:10px;margin-top:16px;}
.thumb{position:relative;width:88px;text-align:center;}
.thumb img{width:88px;height:66px;object-fit:cover;border-radius:7px;border:1.5px solid #e2e8f0;display:block;}
.thumb span{font-size:10px;color:#64748b;display:block;margin-top:3px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
.thumb .rm{position:absolute;top:-5px;right:-5px;width:18px;height:18px;border-radius:50%;background:#ef4444;
  color:white;border:none;font-size:12px;cursor:pointer;line-height:18px;text-align:center;font-weight:bold;}
.thumb .st{font-size:11px;color:#64748b;display:block;margin-top:2px;}
.controls{display:flex;gap:12px;align-items:center;margin-top:18px;flex-wrap:wrap;}
label{font-size:12px;font-weight:600;color:#475569;text-transform:uppercase;letter-spacing:.4px;}
select{padding:8px 12px;border:1.5px solid #e2e8f0;border-radius:8px;font-size:13px;outline:none;transition:border-color .2s;}
select:focus{border-color:#3b82f6;}
.btn{padding:10px 22px;border:none;border-radius:8px;font-size:14px;font-weight:600;cursor:pointer;
  transition:all .2s;display:flex;align-items:center;gap:7px;}
.btn-primary{background:linear-gradient(135deg,#1e40af,#3b82f6);color:white;}
.btn-primary:hover:not(:disabled){transform:translateY(-1px);box-shadow:0 4px 14px rgba(59,130,246,.4);}
.btn-primary:disabled{opacity:.45;cursor:not-allowed;}
.btn-ghost{background:#f1f5f9;color:#475569;}
.btn-ghost:hover{background:#e2e8f0;}
.progress-area{margin-top:14px;display:none;}
.progress-track{background:#e2e8f0;border-radius:99px;height:7px;overflow:hidden;}
.progress-fill{height:100%;background:linear-gradient(90deg,#1e40af,#3b82f6);border-radius:99px;transition:width .3s;width:0%;}
.progress-label{font-size:12px;color:#64748b;margin-top:6px;}
.results-top{display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;}
.results-top h3{margin-bottom:0;}
.badge{display:inline-block;padding:4px 10px;border-radius:99px;font-size:11px;font-weight:600;}
.bg-good{background:#dcfce7;color:#15803d;}
.bg-fair{background:#fef9c3;color:#a16207;}
.bg-poor{background:#fee2e2;color:#b91c1c;}
.badge-yes{background:#fee2e2;color:#b91c1c;}
.badge-no{background:#f0fdf4;color:#166534;}
.cards-grid{display:flex;flex-direction:column;gap:14px;}
.result-card{background:white;border:1px solid #e2e8f0;border-radius:12px;overflow:hidden;display:flex;transition:box-shadow .2s;}
.result-card:hover{box-shadow:0 4px 16px rgba(0,0,0,.08);}
.result-card.card-error{border-color:#fecaca;}
.card-img{width:130px;min-height:110px;flex-shrink:0;cursor:pointer;overflow:hidden;background:#f8fafc;display:flex;align-items:center;justify-content:center;}
.card-img img{width:100%;height:100%;object-fit:cover;display:block;}
.card-body{flex:1;padding:14px 18px;min-width:0;}
.card-top{display:flex;align-items:flex-start;justify-content:space-between;gap:8px;margin-bottom:8px;}
.card-title{font-size:12px;font-weight:700;color:#64748b;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:220px;}
.feature-badge{display:inline-block;padding:5px 12px;border-radius:20px;font-size:13px;font-weight:700;margin-bottom:8px;}
.card-conf{display:flex;align-items:center;gap:8px;margin-bottom:10px;}
.card-conf-track{flex:1;background:#e2e8f0;height:6px;border-radius:99px;overflow:hidden;}
.card-conf-fill{height:100%;border-radius:99px;}
.card-conf-label{font-size:12px;font-weight:700;min-width:38px;color:#475569;}
.card-fields{display:grid;grid-template-columns:repeat(auto-fill, minmax(120px,1fr));gap:8px 16px;}
.card-field-label{font-size:10px;font-weight:700;color:#94a3b8;text-transform:uppercase;letter-spacing:.6px;margin-bottom:2px;}
.card-field-value{font-size:12px;font-weight:600;color:#0f172a;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
.card-footer{display:flex;align-items:center;justify-content:space-between;margin-top:10px;padding-top:8px;border-top:1px solid #f1f5f9;}
.card-error .card-body{display:flex;align-items:center;gap:12px;color:#b91c1c;font-size:13px;padding:20px;}
.cost-card{background:linear-gradient(135deg,#f0f9ff,#f0fdf4);border:1px solid #bae6fd;border-radius:10px;padding:16px;margin-bottom:20px;}
.cost-card h4{font-size:13px;font-weight:700;color:#0f172a;margin-bottom:10px;}
.cost-row{display:flex;justify-content:space-between;align-items:center;padding:6px 0;font-size:12px;border-bottom:1px solid rgba(0,0,0,.05);}
.cost-row:last-child{border-bottom:none;}
.cost-row .label{color:#64748b;font-weight:600;}
.cost-row .val{color:#0f172a;font-weight:700;font-family:monospace;}
@keyframes spin{to{transform:rotate(360deg)}}
.spin{width:14px;height:14px;border:2px solid rgba(255,255,255,.3);border-top-color:white;
  border-radius:50%;animation:spin .7s linear infinite;display:inline-block;}
.modal{position:fixed;inset:0;background:rgba(0,0,0,.8);display:none;z-index:200;justify-content:center;align-items:center;}
.modal.open{display:flex;}
.modal-content{background:white;border-radius:14px;max-width:90vw;max-height:90vh;overflow:auto;position:relative;}
.modal-close{position:absolute;top:12px;right:12px;width:32px;height:32px;background:#f1f5f9;border:none;
  border-radius:50%;cursor:pointer;font-size:18px;line-height:32px;text-align:center;}
.modal-close:hover{background:#e2e8f0;}
.modal-canvas{display:block;max-width:100%;}
.hidden-toggle{display:none;}
.saved-badge{display:none;background:#d1fae5;border:1px solid #6ee7b7;color:#065f46;padding:8px 12px;border-radius:8px;font-size:12px;font-weight:600;}
</style>
</head>
<body>
<div class="sidebar">
  <div class="brand">
    <img src="data:image/png;base64,{{ logo }}" alt="Kanvasa" class="brand-img">
    <div class="brand-name">SmartImageTagger</div>
    <div class="brand-sub">v2.0</div>
  </div>
  <nav class="nav">
    <a href="/dashboard" class="nav-item"><span class="nav-icon">📊</span> Dashboard</a>
    <a href="/analyze" class="nav-item active"><span class="nav-icon">🔍</span> Analyze</a>
    {% if user.role == 'Administrator' %}<a href="/admin" class="nav-item"><span class="nav-icon">⚙️</span> Admin</a>{% endif %}
  </nav>
  <div class="sidebar-footer">
    <div class="user-chip">
      <div class="avatar">{{ user.name[0].upper() }}</div>
      <div>
        <div class="user-name">{{ user.name }}</div>
        <div class="user-role">{{ user.role }}</div>
      </div>
    </div>
    <a href="/logout" class="logout-btn">Logout</a>
  </div>
</div>
<div class="main">
  <div class="topbar">
    <h2>Analyze Images</h2>
  </div>
  <div class="content">
    <div class="card">
      <h3>Upload Images</h3>
      <div class="drop-zone" ondrop="handleDrop(event)" ondragover="event.preventDefault();this.classList.add('active')" ondragleave="this.classList.remove('active')">
        <input type="file" id="fileInput" multiple accept=".jpg,.jpeg,.png,.webp,.gif" onchange="handleFiles(event)">
        <div class="drop-icon">📸</div>
        <p>Drag images here or <b>click to browse</b></p>
        <small>JPG, PNG, WebP, GIF (max 50MB total)</small>
      </div>
      <div class="thumb-grid" id="thumbGrid"></div>
      <div class="controls">
        {% if user.role == 'Administrator' %}
        <label for="modelSelect">Model:</label>
        <select id="modelSelect">
          <option value="claude-haiku-4-5" selected>Haiku 4.5 (Fast)</option>
          <option value="claude-sonnet-4-6">Sonnet 4.6 (Balanced)</option>
          <option value="claude-opus-4-6">Opus 4.6 (Best)</option>
        </select>
        {% endif %}
        <button class="btn btn-primary" id="analyzeBtn" onclick="startAnalysis()">🔍 Analyze Images</button>
        <span class="saved-badge" id="savedBadge">✅ Saved to history</span>
      </div>
    </div>
    <div class="card" id="resultsCard" style="display:none;">
      <div class="progress-area" id="progressArea">
        <div class="progress-track"><div class="progress-fill" id="progressFill"></div></div>
        <div class="progress-label" id="progressLabel"></div>
      </div>
      <div class="results-top">
        <h3>Results</h3>
      </div>
      {% if user.role == 'Administrator' %}
      <div class="cost-card" id="costCard" style="display:none;">
        <h4>💰 Cost Summary</h4>
        <div class="cost-row"><span class="label">Input Tokens:</span><span class="val" id="costInputTokens">0</span></div>
        <div class="cost-row"><span class="label">Output Tokens:</span><span class="val" id="costOutputTokens">0</span></div>
        <div class="cost-row"><span class="label">Cost (USD):</span><span class="val" id="costUSD">$0.00</span></div>
        <div class="cost-row"><span class="label">Cost (INR):</span><span class="val" id="costINR">₹0.00</span></div>
      </div>
      {% endif %}
      <div class="cards-grid" id="tbody"></div>
    </div>
  </div>
</div>
<div class="modal" id="imgModal">
  <div class="modal-content">
    <button class="modal-close" onclick="closeModal()">✕</button>
    <canvas id="modalCanvas" class="modal-canvas"></canvas>
  </div>
</div>
<script>
const logo = '{{ logo }}';
const isAdmin = '{{ user.role }}' === 'Administrator';
let files = [], results = [], totalTokens = 0, totalCostUSD = 0;

function handleDrop(e) {
  e.preventDefault();
  e.target.closest('.drop-zone').classList.remove('active');
  const dt = e.dataTransfer;
  const newFiles = [...dt.files].filter(f=>/image/.test(f.type));
  addFiles(newFiles);
}

function handleFiles(e) {
  addFiles([...e.target.files]);
}

function addFiles(newFiles) {
  const total = files.length + newFiles.length;
  if (total > 50) {
    alert('Maximum 50 images. Currently ' + files.length + ', trying to add ' + newFiles.length);
    return;
  }
  for (const f of newFiles) {
    const url = URL.createObjectURL(f);
    files.push({file: f, url: url});
    renderThumbs();
  }
}

function renderThumbs() {
  const grid = document.getElementById('thumbGrid');
  grid.innerHTML = '';
  files.forEach((item, i) => {
    const thumb = document.createElement('div');
    thumb.className = 'thumb';
    thumb.innerHTML = `<img src="${item.url}"><span title="${item.file.name}">${item.file.name}</span>
      <span class="st">${(item.file.size/1024).toFixed(1)}KB</span>
      <button class="rm" onclick="removeFile(${i})">✕</button>`;
    grid.appendChild(thumb);
  });
  document.getElementById('analyzeBtn').disabled = files.length === 0;
}

function removeFile(i) {
  URL.revokeObjectURL(files[i].url);
  files.splice(i, 1);
  renderThumbs();
}

async function compressImage(file, maxDim, quality) {
  return new Promise(resolve => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      let w = img.width, h = img.height;
      if (w > maxDim || h > maxDim) {
        const r = maxDim / Math.max(w, h);
        w = Math.round(w * r); h = Math.round(h * r);
      }
      const canvas = document.createElement('canvas');
      canvas.width = w; canvas.height = h;
      canvas.getContext('2d').drawImage(img, 0, 0, w, h);
      canvas.toBlob(blob => resolve(blob || file), 'image/jpeg', quality);
    };
    img.onerror = () => { URL.revokeObjectURL(url); resolve(file); };
    img.src = url;
  });
}

async function startAnalysis() {
  if (!files.length) return;
  results = [];
  totalTokens = 0;
  totalCostUSD = 0;
  document.getElementById('tbody').innerHTML='';
  document.getElementById('resultsCard').style.display='block';
  document.getElementById('savedBadge').style.display='none';
  const costCard = document.getElementById('costCard');
  if (costCard) costCard.style.display='none';
  const btn=document.getElementById('analyzeBtn');
  btn.disabled=true; btn.innerHTML='<span class="spin"></span> Analyzing…';
  document.getElementById('progressArea').style.display='block';
  const model = document.getElementById('modelSelect')?.value || 'claude-haiku-4-5';

  for (let i=0; i<files.length; i++) {
    const {file}=files[i];
    const pct=Math.round(i/files.length*100);
    document.getElementById('progressFill').style.width=pct+'%';
    document.getElementById('progressLabel').textContent=`Analyzing ${i+1}/${files.length}: ${file.name}`;

    const compressed = await compressImage(file, 800, 0.70);
    const fd=new FormData(); fd.append('file', compressed, file.name);
    fd.append('model', model);
    fd.append('mode', 'single');
    let row;
    try {
      const res=await fetch('/api/analyze',{method:'POST',body:fd});
      const data=await res.json();
      if (res.ok && !data.error) {
        row = data;
        totalTokens += (data._input_tokens || 0) + (data._output_tokens || 0);
        totalCostUSD += data._cost_usd || 0;
      } else {
        row = {IMAGE:file.name,_error:data.error||`Error ${res.status}`};
      }
    } catch(e) { row={IMAGE:file.name,_error:'Network error'}; }
    row._blobUrl = files[i].url;
    results.push(row);
    if (!row._error && row.features && row.features.length) {
      row.features.forEach((f, idx) => appendRow(row, f, idx));
    } else {
      appendRow(row, null, 0);
    }
  }

  document.getElementById('progressFill').style.width='100%';
  document.getElementById('progressLabel').textContent=`✅ Done — ${files.length} image${files.length>1?'s':''} analyzed`;
  btn.disabled=false; btn.innerHTML='🔍 Analyze Images';

  if (isAdmin && totalTokens > 0) {
    document.getElementById('costCard').style.display='block';
    document.getElementById('costInputTokens').textContent = totalTokens.toLocaleString();
    document.getElementById('costOutputTokens').textContent = totalTokens.toLocaleString();
    document.getElementById('costUSD').textContent = '$' + totalCostUSD.toFixed(6);
    document.getElementById('costINR').textContent = '₹' + (totalCostUSD * 84).toFixed(2);
  }

  const ok=results.filter(r=>!r._error);
  if (ok.length>0) { document.getElementById('savedBadge').style.display='inline'; }
}

function appendRow(result, feature, idx) {
  const card=document.createElement('div');
  card.className='result-card';

  if (!feature) {
    card.classList.add('card-error');
    const imgHtml = result._blobUrl
      ? `<div class="card-img" onclick="openModalImage('${result._blobUrl}','${result.IMAGE.replace(/'/g,"\\'")}')"><img src="${result._blobUrl}"></div>`
      : `<div class="card-img">📸</div>`;
    card.innerHTML=`${imgHtml}<div class="card-body">⚠ ${result._error||'No data'}</div>`;
  } else {
    const featureType = feature.FEATURE_TYPE || '?';
    const typeColor = {'Traffic Sign':'#3b82f6','Stop Sign':'#ef4444','Street Sign':'#10b981','Manhole Cover':'#f59e0b','Traffic Signal':'#8b5cf6'};
    const bgColor = typeColor[featureType] || '#6b7280';
    const confidence = feature.CONFIDENCE || 0;
    const confColor = confidence>=80 ? '#10b981' : confidence>=60 ? '#f59e0b' : '#ef4444';

    const condBadge = (cond) => cond ? `<span class="badge ${cond==='Good'?'bg-good':cond==='Fair'?'bg-fair':'bg-poor'}">${cond}</span>` : '';
    const ynBadge = (yn) => yn ? `<span class="badge ${yn==='Yes'?'badge-yes':'badge-no'}">${yn}</span>` : '';

    const fields = [];
    if (feature.TYPE) fields.push({label:'Sub-Type', value:feature.TYPE});
    if (feature.SIGN_TEXT) fields.push({label:'Sign Text', value:feature.SIGN_TEXT});
    if (feature.CONDITION) fields.push({label:'Condition', value:condBadge(feature.CONDITION), raw:true});
    if (feature.BACK_COLOR) fields.push({label:'Back Color', value:feature.BACK_COLOR});
    if (feature.TEXT_COLOR) fields.push({label:'Text Color', value:feature.TEXT_COLOR});
    if (feature.MUTCD_CODE) fields.push({label:'MUTCD Code', value:feature.MUTCD_CODE});
    if (feature.OBSTRUCTED) fields.push({label:'Obstructed', value:ynBadge(feature.OBSTRUCTED), raw:true});
    if (feature.SUPPORT_TYPE) fields.push({label:'Support Type', value:feature.SUPPORT_TYPE});
    if (feature.SUPPORT_MATERIAL) fields.push({label:'Material', value:feature.SUPPORT_MATERIAL});
    if (feature.SUPPORT_CONDITION) fields.push({label:'Support Cond.', value:condBadge(feature.SUPPORT_CONDITION), raw:true});

    const fieldsHtml = fields.map(f =>
      `<div class="card-field"><div class="card-field-label">${f.label}</div><div class="card-field-value">${f.raw?f.value:`${f.value}`}</div></div>`
    ).join('');

    const imgHtml = result._blobUrl
      ? `<div class="card-img" onclick="openModalImage('${result._blobUrl}','${result.IMAGE.replace(/'/g,"\\'")}')"><img src="${result._blobUrl}"></div>`
      : `<div class="card-img">📸</div>`;

    const costHtml = isAdmin ? `<span style="font-weight:700;color:#0f172a;">₹${((result._cost_inr||0)/Math.max(result.features?.length||1,1)).toFixed(2)}</span>` : '';

    card.innerHTML=`${imgHtml}<div class="card-body">
      <div class="card-top">
        <div class="card-title">${result.IMAGE}</div>
        <button class="btn btn-ghost" style="padding:4px 8px;font-size:12px;flex-shrink:0;" onclick="openModalImage('${result._blobUrl}','${result.IMAGE.replace(/'/g,"\\'")}')">🔍</button>
      </div>
      <div class="feature-badge" style="background:${bgColor}20;color:${bgColor};border:1px solid ${bgColor}40;">${featureType}</div>
      <div class="card-conf">
        <div class="card-conf-track"><div class="card-conf-fill" style="width:${confidence}%;background:${confColor};"></div></div>
        <span class="card-conf-label">${confidence}%</span>
      </div>
      <div class="card-fields">${fieldsHtml}</div>
      <div class="card-footer">
        <span style="font-size:11px;color:#94a3b8;">#${document.getElementById('tbody').children.length + 1}</span>
        ${costHtml}
      </div>
    </div>`;
  }
  document.getElementById('tbody').appendChild(card);
}

function openModalImage(url, name) {
  const canvas = document.getElementById('modalCanvas');
  const img = new Image();
  img.onload = () => {
    canvas.width = img.width;
    canvas.height = img.height;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(img, 0, 0);
    document.getElementById('imgModal').classList.add('open');
  };
  img.src = url;
}

function closeModal() {
  document.getElementById('imgModal').classList.remove('open');
}

document.addEventListener('keydown', e => { if(e.key==='Escape') closeModal(); });
</script>
</body>
</html>"""

ADMIN_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Admin · SmartImageTagger</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:#f1f5f9;color:#0f172a;display:flex;min-height:100vh;}
.sidebar{width:240px;min-height:100vh;background:#0d1f0d;display:flex;flex-direction:column;flex-shrink:0;position:fixed;left:0;top:0;bottom:0;z-index:100;}
.brand{padding:18px 20px 16px;border-bottom:1px solid rgba(201,168,76,.15);}
.brand-img{width:44px;height:44px;object-fit:contain;border-radius:5px;display:block;margin-bottom:8px;}
.brand-name{font-size:15px;font-weight:800;color:white;letter-spacing:-.3px;}
.brand-sub{font-size:10px;color:#c9a84c;font-weight:600;text-transform:uppercase;letter-spacing:1px;margin-top:2px;}
.nav{padding:16px 12px;flex:1;}
.nav-item{display:flex;align-items:center;gap:10px;padding:10px 12px;border-radius:8px;
  color:#94a3b8;text-decoration:none;font-size:14px;font-weight:500;margin-bottom:2px;transition:all .15s;}
.nav-item:hover{background:rgba(201,168,76,.1);color:#c9a84c;}
.nav-item.active{background:linear-gradient(135deg,#2a5a1a,#4a8a2a);color:white;font-weight:600;border-left:3px solid #c9a84c;}
.nav-icon{font-size:16px;width:20px;text-align:center;}
.sidebar-footer{padding:16px 12px;border-top:1px solid rgba(201,168,76,.1);}
.user-chip{display:flex;align-items:center;gap:10px;padding:8px 10px;border-radius:8px;background:rgba(255,255,255,.05);margin-bottom:8px;}
.avatar{width:32px;height:32px;border-radius:50%;background:linear-gradient(135deg,#c9a84c,#e8c96a);
  display:flex;align-items:center;justify-content:center;font-size:14px;font-weight:700;color:#0d1f0d;flex-shrink:0;}
.user-name{font-size:13px;font-weight:600;color:white;}
.user-role{font-size:11px;color:#94a3b8;}
.logout-btn{display:block;text-align:center;padding:8px;border-radius:7px;background:rgba(239,68,68,.12);
  color:#f87171;text-decoration:none;font-size:13px;font-weight:600;}
.logout-btn:hover{background:rgba(239,68,68,.2);}
.main{margin-left:240px;flex:1;display:flex;flex-direction:column;}
.topbar{background:white;padding:16px 28px;display:flex;justify-content:space-between;align-items:center;
  border-bottom:1px solid #e2e8f0;position:sticky;top:0;z-index:50;}
.topbar h2{font-size:18px;font-weight:700;}
.content{padding:24px 28px;flex:1;overflow-y:auto;}
.card{background:white;border-radius:12px;padding:24px;box-shadow:0 1px 3px rgba(0,0,0,.06);margin-bottom:20px;}
.card h3{font-size:14px;font-weight:700;color:#0f172a;margin-bottom:16px;}
.category-item{border:1px solid #e2e8f0;border-radius:10px;padding:16px;margin-bottom:12px;transition:all .2s;}
.category-item:hover{background:#f8fafc;}
.category-header{display:flex;align-items:center;justify-content:space-between;margin-bottom:12px;}
.category-title{font-size:15px;font-weight:700;color:#0f172a;}
.category-desc{font-size:12px;color:#64748b;margin-bottom:10px;line-height:1.5;}
.toggle{position:relative;display:inline-block;width:48px;height:28px;}
.toggle input{opacity:0;width:0;height:0;}
.toggle-slider{position:absolute;cursor:pointer;top:0;left:0;right:0;bottom:0;background:#cbd5e1;border-radius:99px;transition:.3s;}
.toggle input:checked+.toggle-slider{background:#10b981;}
.toggle-slider:before{position:absolute;content:"";height:22px;width:22px;left:3px;bottom:3px;
  background:white;border-radius:50%;transition:.3s;}
.toggle input:checked+.toggle-slider:before{left:23px;}
.field-list{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px;}
.field-tag{background:#f1f5f9;border:1px solid #e2e8f0;padding:4px 10px;border-radius:6px;
  font-size:11px;font-weight:600;color:#475569;}
.btn{padding:10px 22px;border:none;border-radius:8px;font-size:14px;font-weight:600;cursor:pointer;
  transition:all .2s;display:flex;align-items:center;gap:7px;}
.btn-primary{background:linear-gradient(135deg,#1e40af,#3b82f6);color:white;}
.btn-primary:hover{transform:translateY(-1px);box-shadow:0 4px 14px rgba(59,130,246,.4);}
.status-msg{padding:12px 16px;border-radius:8px;margin-bottom:16px;font-size:13px;font-weight:600;display:none;}
.status-msg.success{background:#d1fae5;border:1px solid #6ee7b7;color:#065f46;}
.status-msg.error{background:#fee2e2;border:1px solid #fecaca;color:#b91c1c;}
</style>
</head>
<body>
<div class="sidebar">
  <div class="brand">
    <img src="data:image/png;base64,{{ logo }}" alt="Kanvasa" class="brand-img">
    <div class="brand-name">SmartImageTagger</div>
    <div class="brand-sub">v2.0</div>
  </div>
  <nav class="nav">
    <a href="/dashboard" class="nav-item"><span class="nav-icon">📊</span> Dashboard</a>
    <a href="/analyze" class="nav-item"><span class="nav-icon">🔍</span> Analyze</a>
    <a href="/admin" class="nav-item active"><span class="nav-icon">⚙️</span> Admin</a>
  </nav>
  <div class="sidebar-footer">
    <div class="user-chip">
      <div class="avatar">{{ user.name[0].upper() }}</div>
      <div>
        <div class="user-name">{{ user.name }}</div>
        <div class="user-role">{{ user.role }}</div>
      </div>
    </div>
    <a href="/logout" class="logout-btn">Logout</a>
  </div>
</div>
<div class="main">
  <div class="topbar">
    <h2>Admin · Category Configuration</h2>
  </div>
  <div class="content">
    <div class="card">
      <div id="statusMsg" class="status-msg"></div>
      <h3>Feature Categories</h3>
      <p style="font-size:13px;color:#64748b;margin-bottom:16px;">Toggle category detection on/off and select which fields to extract for each category.</p>
      <div id="categoriesContainer"></div>
      <button class="btn btn-primary" onclick="saveConfig()">💾 Save Configuration</button>
    </div>
  </div>
</div>
<script>
const logo = '{{ logo }}';
let config = {{ categories | tojson }};
const allFields = {{ all_fields | tojson }};

function renderCategories() {
  const container = document.getElementById('categoriesContainer');
  container.innerHTML = '';

  for (const [catName, catData] of Object.entries(config)) {
    const item = document.createElement('div');
    item.className = 'category-item';
    item.innerHTML = `
      <div class="category-header">
        <div>
          <div class="category-title">${catName}</div>
          <div class="category-desc">${catData.description}</div>
        </div>
        <label class="toggle">
          <input type="checkbox" ${catData.enabled?'checked':''} onchange="config['${catName}'].enabled=this.checked">
          <span class="toggle-slider"></span>
        </label>
      </div>
      <div style="font-size:12px;color:#64748b;margin-bottom:8px;">Fields to extract:</div>
      <div class="field-list">
        ${Object.keys(allFields).map(field => `
          <label style="display:flex;align-items:center;gap:6px;padding:4px 8px;border-radius:6px;background:#f8fafc;cursor:pointer;">
            <input type="checkbox" ${(catData.fields||[]).includes(field)?'checked':''}
              onchange="updateFields('${catName}','${field}',this.checked)">
            <span style="font-size:11px;font-weight:600;color:#475569;">${field}</span>
          </label>
        `).join('')}
      </div>
    `;
    container.appendChild(item);
  }
}

function updateFields(catName, field, checked) {
  if (!config[catName].fields) config[catName].fields = [];
  if (checked) {
    if (!config[catName].fields.includes(field)) config[catName].fields.push(field);
  } else {
    config[catName].fields = config[catName].fields.filter(f => f !== field);
  }
}

async function saveConfig() {
  try {
    const res = await fetch('/api/admin/config', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(config)
    });
    const data = await res.json();
    const msg = document.getElementById('statusMsg');
    if (res.ok) {
      msg.className = 'status-msg success';
      msg.textContent = '✅ Configuration saved successfully';
    } else {
      msg.className = 'status-msg error';
      msg.textContent = '❌ Error: ' + (data.error || 'Unknown error');
    }
    msg.style.display = 'block';
    setTimeout(() => msg.style.display = 'none', 3000);
  } catch (e) {
    const msg = document.getElementById('statusMsg');
    msg.className = 'status-msg error';
    msg.textContent = '❌ Network error: ' + e.message;
    msg.style.display = 'block';
  }
}

renderCategories();
</script>
</body>
</html>"""

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    print(f"\n🌿 SmartImageTagger — KanvasaTech")
    print(f"   http://localhost:{port}")
    print(f"   Login: admin@kanvasatech.com / Admin@123\n")
    app.run(debug=False, port=port, host="0.0.0.0")
