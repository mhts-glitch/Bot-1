"""
Bot-1 System — Web Dashboard + Bot API
Zero-dependency server (Python stdlib only). Binds 0.0.0.0:8000.

Run:  python3 app.py
"""
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from bot import bot_reply, COMMANDS, START_TIME, uptime_str

HOST = "0.0.0.0"
PORT = 8000

stats = {"messages": 0, "commands": 0}
activity_log = []  # list of {time, user, reply}


def log_activity(user_msg, reply):
    activity_log.append({
        "time": time.strftime("%H:%M:%S"),
        "user": user_msg[:80],
        "reply": reply[:120],
    })
    if len(activity_log) > 50:
        activity_log.pop(0)


DASHBOARD = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Bot-1 System</title>
<style>
  :root{
    --bg:#0b0f1a; --panel:#121a2e; --panel2:#0f1626; --line:#1e2a45;
    --text:#e6ecf7; --muted:#8b9bb8; --accent:#4f8cff; --accent2:#22c55e;
    --radius:14px;
  }
  *{box-sizing:border-box}
  body{margin:0;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;background:var(--bg);color:var(--text)}
  header{display:flex;align-items:center;justify-content:space-between;padding:16px 24px;border-bottom:1px solid var(--line);background:var(--panel2);position:sticky;top:0;z-index:10}
  .brand{display:flex;align-items:center;gap:12px}
  .logo{width:40px;height:40px;border-radius:12px;background:linear-gradient(135deg,#4f8cff,#7c3aed);display:grid;place-items:center;font-size:22px}
  .brand h1{margin:0;font-size:20px}
  .brand p{margin:2px 0 0;color:var(--muted);font-size:13px}
  .status{display:flex;align-items:center;gap:14px;font-size:14px;color:var(--muted)}
  .pill{display:inline-flex;align-items:center;gap:8px;background:#0d2b1a;color:#4ade80;border:1px solid #14532d;padding:6px 12px;border-radius:999px;font-weight:600}
  .dot{width:9px;height:9px;border-radius:50%;background:#22c55e;box-shadow:0 0 8px #22c55e;animation:pulse 1.6s infinite}
  @keyframes pulse{0%,100%{opacity:1}50%{opacity:.4}}
  main{max-width:1180px;margin:0 auto;padding:24px;display:grid;grid-template-columns:1fr 340px;gap:20px}
  @media(max-width:900px){main{grid-template-columns:1fr}}
  .card{background:var(--panel);border:1px solid var(--line);border-radius:var(--radius);padding:18px}
  .stats{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:20px}
  @media(max-width:700px){.stats{grid-template-columns:repeat(2,1fr)}}
  .stat{background:var(--panel);border:1px solid var(--line);border-radius:var(--radius);padding:16px}
  .stat .label{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.08em}
  .stat .value{font-size:30px;font-weight:800;margin-top:6px}
  .stat .sub{color:var(--muted);font-size:13px;margin-top:2px}
  .chat-card{display:flex;flex-direction:column;height:560px}
  .chat-head{display:flex;justify-content:space-between;align-items:center;margin-bottom:12px}
  .chat-head h2,.side h2{margin:0;font-size:16px}
  .chat-head span{color:var(--muted);font-size:13px}
  #messages{flex:1;overflow-y:auto;display:flex;flex-direction:column;gap:12px;padding:6px 2px}
  .msg{max-width:82%;padding:11px 14px;border-radius:14px;line-height:1.45;font-size:15px;white-space:pre-wrap;word-break:break-word}
  .msg.bot{background:#1a2745;align-self:flex-start;border-bottom-left-radius:4px}
  .msg.user{background:linear-gradient(135deg,#2563eb,#4f8cff);align-self:flex-end;border-bottom-right-radius:4px}
  .msg .who{font-size:11px;opacity:.75;display:block;margin-bottom:4px;font-weight:700;letter-spacing:.04em}
  .typing{color:var(--muted);font-size:13px;font-style:italic}
  .chips{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}
  .chip{background:#1a2745;border:1px solid var(--line);color:var(--text);padding:7px 12px;border-radius:999px;font-size:13px;cursor:pointer}
  .chip:hover{background:#24365e}
  .composer{display:flex;gap:10px}
  #input{flex:1;background:var(--panel2);border:1px solid var(--line);color:var(--text);border-radius:10px;padding:13px 14px;font-size:15px;outline:none}
  #input:focus{border-color:var(--accent)}
  #send{background:var(--accent);border:none;color:#fff;font-weight:700;padding:0 22px;border-radius:10px;cursor:pointer;font-size:15px}
  #send:hover{background:#3b76e1}
  .side{display:flex;flex-direction:column;gap:20px}
  .cmd{display:flex;justify-content:space-between;gap:10px;padding:10px 0;border-bottom:1px solid var(--line);cursor:pointer}
  .cmd:last-child{border-bottom:none}
  .cmd code{background:#0b1220;padding:4px 8px;border-radius:6px;font-size:13px;color:#93c5fd}
  .cmd span{color:var(--muted);font-size:13px;text-align:right}
  .log-item{font-size:13px;padding:9px 0;border-bottom:1px solid var(--line)}
  .log-item:last-child{border-bottom:none}
  .log-item b{color:#93c5fd}
  .log-item .t{color:var(--muted);font-size:12px}
  .empty{color:var(--muted);font-size:14px}
  footer{text-align:center;color:var(--muted);font-size:13px;padding:10px 24px 28px}
</style>
</head>
<body>
<header>
  <div class="brand">
    <div class="logo">🤖</div>
    <div><h1>Bot-1 System</h1><p>Dashboard &amp; live bot console</p></div>
  </div>
  <div class="status">
    <span>Uptime: <b id="uptime" style="color:var(--text)">…</b></span>
    <span class="pill"><span class="dot"></span> ONLINE</span>
  </div>
</header>

<main>
  <section>
    <div class="stats">
      <div class="stat"><div class="label">Messages</div><div class="value" id="st-messages">0</div><div class="sub">handled by bot</div></div>
      <div class="stat"><div class="label">Commands</div><div class="value" id="st-commands">0</div><div class="sub">run this session</div></div>
      <div class="stat"><div class="label">Uptime</div><div class="value" id="st-uptime">0s</div><div class="sub">since start</div></div>
      <div class="stat"><div class="label">Status</div><div class="value" style="color:#4ade80">Live</div><div class="sub">port 8000 · 0.0.0.0</div></div>
    </div>

    <div class="card chat-card">
      <div class="chat-head"><h2>💬 Chat with Bot-1</h2><span>Try: <code>/help</code>, <code>7 * 8</code>, <code>/joke</code></span></div>
      <div id="messages"></div>
      <div class="chips" id="chips"></div>
      <form class="composer" id="form">
        <input id="input" placeholder="Type a message or command… (Enter to send)" autocomplete="off">
        <button id="send" type="submit">Send</button>
      </form>
    </div>
  </section>

  <aside class="side">
    <div class="card">
      <h2>⚡ Commands</h2>
      <div id="commands"></div>
    </div>
    <div class="card">
      <h2>📋 Activity Log</h2>
      <div id="log"><p class="empty">No activity yet — send a message to the bot.</p></div>
    </div>
  </aside>
</main>
<footer>Bot-1 · Python stdlib server · No external dependencies · <span id="clock"></span></footer>

<script>
const $ = id => document.getElementById(id);
const msgs = $("messages");

function addMsg(who, text){
  const d = document.createElement("div");
  d.className = "msg " + (who === "You" ? "user" : "bot");
  const label = document.createElement("span");
  label.className = "who"; label.textContent = who.toUpperCase();
  d.appendChild(label);
  d.appendChild(document.createTextNode(text));
  msgs.appendChild(d);
  msgs.scrollTop = msgs.scrollHeight;
}

async function refreshStats(){
  try{
    const r = await fetch("/api/status"); const s = await r.json();
    $("st-messages").textContent = s.messages;
    $("st-commands").textContent = s.commands;
    $("st-uptime").textContent = s.uptime;
    $("uptime").textContent = s.uptime;
    $("clock").textContent = "Server time (UTC): " + s.server_time;
    const log = $("log");
    if(s.log.length){
      log.innerHTML = s.log.slice().reverse().map(e =>
        `<div class="log-item"><span class="t">${e.time}</span> <b>You:</b> ${escapeHtml(e.user)}<br><span class="t">Bot:</span> ${escapeHtml(e.reply)}</div>`
      ).join("");
    }
  }catch(e){}
}
function escapeHtml(s){return s.replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));}

async function send(text){
  if(!text.trim()) return;
  addMsg("You", text);
  const typing = document.createElement("div");
  typing.className = "typing"; typing.textContent = "Bot-1 is typing…";
  msgs.appendChild(typing); msgs.scrollTop = msgs.scrollHeight;
  try{
    const r = await fetch("/api/chat", {method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify({message:text})});
    const data = await r.json();
    typing.remove();
    addMsg("Bot-1", data.reply);
  }catch(e){
    typing.remove();
    addMsg("Bot-1", "⚠️ Could not reach the bot server. Is it still running?");
  }
  refreshStats();
}

$("form").addEventListener("submit", e => {
  e.preventDefault();
  const v = $("input").value; $("input").value = "";
  send(v);
});

async function loadCommands(){
  const r = await fetch("/api/commands"); const data = await r.json();
  $("commands").innerHTML = data.commands.map(c =>
    `<div class="cmd" data-cmd="${escapeHtml(c.cmd)}"><code>${escapeHtml(c.cmd)}</code><span>${escapeHtml(c.desc)}</span></div>`
  ).join("");
  $("chips").innerHTML = data.commands.slice(0,6).map(c =>
    `<button class="chip" data-cmd="${escapeHtml(c.cmd)}">${escapeHtml(c.cmd)}</button>`
  ).join("");
  document.querySelectorAll("[data-cmd]").forEach(el => el.addEventListener("click", () => send(el.dataset.cmd)));
}

loadCommands();
refreshStats();
setInterval(refreshStats, 2000);
addMsg("Bot-1", "Hello! 👋 I'm Bot-1, your assistant. Type /help to see what I can do, or just say hi!");
</script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # quiet

    def _send(self, code, body, ctype="application/json"):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self):
        self._send(204, "")

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            self._send(200, DASHBOARD, "text/html; charset=utf-8")
        elif path == "/api/status":
            from datetime import datetime, timezone
            payload = {
                "status": "online",
                "uptime": uptime_str(),
                "messages": stats["messages"],
                "commands": stats["commands"],
                "server_time": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
                "log": activity_log,
            }
            self._send(200, json.dumps(payload))
        elif path == "/api/commands":
            self._send(200, json.dumps({"commands": COMMANDS}))
        elif path == "/health":
            self._send(200, json.dumps({"status": "ok"}))
        else:
            self._send(404, json.dumps({"error": "not found"}))

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/api/chat":
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length).decode() if length else "{}"
            try:
                message = json.loads(raw).get("message", "")
            except Exception:
                message = ""
            reply = bot_reply(message, stats)
            log_activity(message, reply)
            self._send(200, json.dumps({"reply": reply}))
        else:
            self._send(404, json.dumps({"error": "not found"}))


if __name__ == "__main__":
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"🤖 Bot-1 System running at http://{HOST}:{PORT}")
    print("   Dashboard:  /")
    print("   API:        /api/status  /api/chat  /api/commands")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Bot-1…")
