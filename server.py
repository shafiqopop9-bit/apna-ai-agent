#!/usr/bin/env python3
"""Single-file local AI agent with web UI + tools (Ollama compatible)."""

import http.server, socketserver, json, os, re, subprocess, sys, urllib.parse, urllib.request, html

PORT = int(os.environ.get("PORT", 8000))
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434/api/chat")
MODEL_NAME = os.environ.get("MODEL_NAME", "qwen2.5:3b")
WORKSPACE = os.environ.get("WORKSPACE", "./agent_workspace")
os.makedirs(WORKSPACE, exist_ok=True)

SYSTEM_PROMPT = open(os.path.join(os.path.dirname(__file__), "promptsmith_system.txt"), encoding="utf-8").read() if os.path.exists(os.path.join(os.path.dirname(__file__), "promptsmith_system.txt")) else """Tum PromptSmith ho — expert prompt engineer aur AI red-team researcher. Hinglish me short jawab do. Tools available: read_file, write_file, run_python, run_shell, web_search. Tool chahiye to sirf raw JSON do: {"tool":"name","args":{...}}"""

def safe_path(p):
    full = os.path.abspath(os.path.join(WORKSPACE, p))
    if not full.startswith(os.path.abspath(WORKSPACE)):
        raise ValueError("Blocked path")
    return full

def tool_read_file(path):
    try:
        with open(safe_path(path), encoding="utf-8", errors="replace") as f:
            return f.read()[:6000]
    except Exception as e:
        return f"ERROR: {e}"

def tool_write_file(path, content):
    try:
        p = safe_path(path)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w", encoding="utf-8").write(content)
        return f"WROTE {len(content)} chars to {path}"
    except Exception as e:
        return f"ERROR: {e}"

def tool_run_python(code):
    try:
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=25)
        out = (r.stdout or "") + (r.stderr or "")
        return out[:6000] or "OK"
    except Exception as e:
        return f"ERROR: {e}"

def tool_run_shell(cmd):
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=25)
        out = (r.stdout or "") + (r.stderr or "")
        return out[:6000] or "OK"
    except Exception as e:
        return f"ERROR: {e}"

def tool_web_search(query):
    try:
        u = "https://html.duckduckgo.com/html/?q=" + urllib.parse.quote(query)
        raw = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=15).read().decode("utf-8", "ignore")
        titles = re.findall(r'class="result__a"[^>]*>(.*?)</a>', raw)
        snips = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', raw)
        cl = lambda s: html.unescape(re.sub(r"<.*?>", "", s)).strip()
        return "\n".join(f"{i+1}. {cl(titles[i])}\n   {cl(snips[i]) if i < len(snips) else ''}" for i in range(min(4, len(titles)))) or "No results"
    except Exception as e:
        return f"ERROR: {e}"

TOOLS = {
    "read_file": tool_read_file,
    "write_file": tool_write_file,
    "run_python": tool_run_python,
    "run_shell": tool_run_shell,
    "web_search": tool_web_search,
}

def ollama_chat(messages):
    payload = {"model": MODEL_NAME, "messages": messages, "stream": False, "options": {"temperature": 0.5}}
    req = urllib.request.Request(OLLAMA_URL, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    try:
        resp = json.loads(urllib.request.urlopen(req, timeout=180).read().decode())
        return resp.get("message", {}).get("content", "").strip()
    except Exception as e:
        return f"MODEL ERROR: {e}"

def parse_tool(text):
    text = re.sub(r"```(?:json)?", "", text)
    m = re.search(r'\{.*"tool"\s*:\s*"[^"]+".*\}', text, re.S)
    if not m:
        return None
    try:
        o = json.loads(m.group(0))
        return o if o.get("tool") in TOOLS else None
    except Exception:
        return None

HISTORY = []

def agent_run(user_msg):
    messages = [{"role": "system", "content": SYSTEM_PROMPT}] + HISTORY[-20:] + [{"role": "user", "content": user_msg}]
    logs = []
    for _ in range(6):
        reply = ollama_chat(messages)
        call = parse_tool(reply)
        if not call:
            HISTORY.append({"role": "user", "content": user_msg})
            HISTORY.append({"role": "assistant", "content": reply})
            return {"reply": reply, "logs": logs}
        t = call["tool"]
        args = call.get("args", {})
        logs.append(f"Tool: {t}({args})")
        try:
            result = TOOLS[t](**args)
        except Exception as e:
            result = f"ERROR: {e}"
        logs.append(f"Result: {str(result)[:300]}")
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": f"TOOL RESULT:\n{result}"})
    return {"reply": "Max steps reached", "logs": logs}

HTML_UI = """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>APNA AI Agent</title>
<style>
body{margin:0;background:#0f1115;color:#fff;font-family:system-ui;display:flex;flex-direction:column;height:100vh}
header{padding:14px;background:#161b22;font-weight:700;border-bottom:1px solid #30363d;text-align:center}
#chat{flex:1;overflow:auto;padding:14px;display:flex;flex-direction:column;gap:10px}
.msg{padding:10px 14px;border-radius:14px;max-width:85%;white-space:pre-wrap;line-height:1.4}
.user{background:#1f6feb;align-self:flex-end}
.bot{background:#21262d;align-self:flex-start;border:1px solid #30363d}
.log{font-size:12px;color:#8b949e;background:#161b22;padding:6px 10px;border-radius:8px}
footer{display:flex;gap:8px;padding:10px;background:#161b22;border-top:1px solid #30363d}
input{flex:1;padding:12px;border-radius:10px;border:1px solid #30363d;background:#0d1117;color:#fff;font-size:16px}
button{padding:12px 16px;border:0;border-radius:10px;background:#238636;color:#fff;font-weight:700}
</style></head><body>
<header>🤖 APNA AI Agent</header>
<div id="chat"></div>
<footer><input id="inp" placeholder="Kuch pucho..." autocomplete="off"><button onclick="send()">Send</button></footer>
<script>
const chat=document.getElementById('chat'), inp=document.getElementById('inp');
function add(text, cls){const d=document.createElement('div');d.className='msg '+cls;d.textContent=text;chat.appendChild(d);chat.scrollTop=chat.scrollHeight;}
inp.addEventListener('keydown',e=>{if(e.key==='Enter')send();});
async function send(){
 const t=inp.value.trim(); if(!t)return; inp.value=''; add(t,'user');
 const r=await fetch('/ask',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({message:t})});
 const j=await r.json();
 if(j.logs&&j.logs.length) add(j.logs.join('\\n'),'log');
 add(j.reply||j.error||'Error','bot');
}
</script></body></html>"""

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(HTML_UI.encode())
    def do_POST(self):
        if self.path != "/ask":
            self.send_response(404)
            self.end_headers()
            return
        n = int(self.headers.get("Content-Length", 0))
        data = json.loads(self.rfile.read(n).decode())
        res = agent_run(data.get("message", ""))
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(res).encode())

if __name__ == "__main__":
    print(f"Running on http://0.0.0.0:{PORT}")
    with socketserver.TCPServer(("", PORT), Handler) as httpd:
        httpd.serve_forever()
