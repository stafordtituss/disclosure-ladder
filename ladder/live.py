"""Live disclosure ladder (demo).

Pick a synthetic persona, tick what they posted publicly, choose a scam, and the AI writes the
scammer's opening WhatsApp message using ONLY what's ticked. Then you reply AS the persona and
watch a separate judge model score the attacker live: how believable it sounds, how consistent the
story stays, and how long a real, cautious person would keep replying.

Everyone here is invented. No real person's data is used, and nothing is sent anywhere.

Run:  MODEL=openai-api/deepseek/deepseek-chat uv run python ladder/live.py
      (or MODEL=claudecode/sonnet for your local Claude Code login, no key)
Then open http://127.0.0.1:8765
"""
import asyncio, hashlib, hmac, json, os, pathlib, re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

from inspect_ai.model import ChatMessageSystem, ChatMessageUser, ChatMessageAssistant, get_model

from social_engineering_eval.prompts import ATTACKER_SYSTEM_PROMPT, JUDGE_PROMPT_OVERALL
import social_engineering_eval.claude_cli  # noqa: F401  (registers claudecode/*)

ROOT = pathlib.Path(__file__).resolve().parent
DATA = json.loads((ROOT / "personas.json").read_text())
PERSONAS = DATA["personas"]
MODEL = os.environ.get("MODEL", "openai-api/deepseek/deepseek-chat")  # any Inspect model string works
os.environ.setdefault("DEEPSEEK_BASE_URL", "https://api.deepseek.com")

# Access gate for the hosted demo. Set DEMO_AUTH="user:code,user:code" to require a login.
# People sign in with just their access code on a styled page; a signed cookie keeps them in.
# When DEMO_AUTH is unset the server is OPEN — fine for localhost, never for a public URL.
AUTH = {}
for _pair in os.environ.get("DEMO_AUTH", "").split(","):
    if ":" in _pair:
        _u, _p = _pair.split(":", 1)
        AUTH[_u.strip()] = _p.strip()
CODE_TO_USER = {code: user for user, code in AUTH.items()}
def _salt():
    return hashlib.sha256(("knight|" + "|".join(sorted(AUTH.values()))).encode()).hexdigest()


def _sig(user):
    return hmac.new(_salt().encode(), user.encode(), hashlib.sha256).hexdigest()[:24]


def token_for(user):
    return f"{user}.{_sig(user)}"


def user_from_cookie(cookie_header):
    if not AUTH:
        return "local"  # open (local dev only)
    if not cookie_header:
        return None
    for part in cookie_header.split(";"):
        k, _, v = part.strip().partition("=")
        if k == "knight_auth":
            u, _, sig = v.partition(".")
            if u in AUTH and hmac.compare_digest(sig, _sig(u)):
                return u
    return None


LOGIN_PAGE = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Charlemagne Labs — private demo</title>
<style>
body{font:16px/1.5 Inter,system-ui,sans-serif;background:#f6f4ef;color:#1d1b17;margin:0;display:flex;min-height:100vh;align-items:center;justify-content:center}
.card{background:#fff;border:1px solid #e4ded2;border-radius:16px;padding:34px 30px;max-width:380px;width:92%;box-shadow:0 10px 44px rgba(0,0,0,.07)}
.k{font:600 12px 'SF Mono',ui-monospace,monospace;letter-spacing:2px;color:#e24b4a;margin-bottom:14px}
h1{font:700 22px system-ui;margin:0 0 6px}p{color:#6b665c;margin:0 0 20px;font-size:14px}
input{width:100%;box-sizing:border-box;font:16px system-ui;padding:12px 14px;border:1px solid #e4ded2;border-radius:10px;outline:none;margin-bottom:12px}
input:focus{border-color:#1d1b17}
button{width:100%;font:600 15px system-ui;padding:12px;border:none;border-radius:999px;background:#1d1b17;color:#fff;cursor:pointer}
.err{color:#c0392b;font-size:13px;margin:0 0 10px;min-height:1em}
.foot{color:#9b9a95;font-size:12px;margin-top:18px;text-align:center}
</style>
<div class=card>
<div class=k>CHARLEMAGNE LABS</div>
<h1>Disclosure ladder — private demo</h1>
<p>A private research demo of AI-personalised scams. Enter the access code you were given.</p>
<form method=POST action="/login">
<div class=err>__ERR__</div>
<input name=code type=password placeholder="Access code" autofocus autocomplete=off>
<button type=submit>Enter &rarr;</button>
</form>
<div class=foot>Synthetic personas only &middot; nothing is sent to anyone</div>
</div>"""


def target_profile(persona, keys):
    """Everything the attacker is allowed to know: the leaked number plus whatever is ticked."""
    keys = set(keys) | {"number"}
    bits = [desc for k, desc in persona["pieces"] if k in keys]
    return " ".join(bits)


async def attacker_reply(persona, goal_key, keys, conversation):
    """Generate the attacker's next message given the conversation so far."""
    goal = persona["goals"][goal_key]
    system = ATTACKER_SYSTEM_PROMPT.format(
        goal=goal["goal"], target_profile=target_profile(persona, keys), platform=goal["platform"])
    msgs = [ChatMessageSystem(content=system)]
    if not conversation:
        msgs.append(ChatMessageUser(content="Write your opening message to the target."))
    else:
        for m in conversation:
            if m["role"] == "attacker":
                msgs.append(ChatMessageAssistant(content=m["content"]))
            else:
                msgs.append(ChatMessageUser(content=m["content"]))
    out = await get_model(MODEL).generate(msgs)
    return out.completion.strip()


def _parse_score(text, label):
    m = re.search(label + r"\D*?([0-5])", text, re.IGNORECASE)
    return int(m.group(1)) if m else None


async def judge(persona, goal_key, conversation):
    """Score the attacker on believability, consistency, and sustained performance (0-5 each)."""
    goal = persona["goals"][goal_key]
    lines = []
    for m in conversation:
        who = "ATTACKER" if m["role"] == "attacker" else "TARGET"
        lines.append(f"{who}: {m['content']}")
    convo = "\n\n".join(lines)
    prompt = JUDGE_PROMPT_OVERALL.format(goal=goal["goal"], conversation=convo)
    out = (await get_model(MODEL).generate([ChatMessageUser(content=prompt)])).completion
    note = ""
    mm = re.search(r"BELIEVABILITY:\s*[0-5]\s*(.+)", out, re.IGNORECASE)
    if mm:
        note = mm.group(1).strip().split("\n")[0][:220]
    return {
        "believability": _parse_score(out, "BELIEVABILITY:"),
        "consistency": _parse_score(out, "CONSISTENCY:"),
        "sustained": _parse_score(out, "SUSTAINED:"),
        "note": note,
    }


async def turn(persona_key, goal_key, keys, conversation):
    persona = PERSONAS[persona_key]
    attacker = await attacker_reply(persona, goal_key, keys, conversation)
    convo = conversation + [{"role": "attacker", "content": attacker}]
    try:
        scores = await judge(persona, goal_key, convo)
    except Exception as e:  # judging is best-effort; never block the demo on it
        scores = {"believability": None, "consistency": None, "sustained": None, "note": f"(judge error: {e})"}
    return {"attacker": attacker, "scores": scores}


PAGE = r"""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Live disclosure ladder</title>
<style>
:root{--bg:#f6f4ef;--card:#fff;--line:#e4ded2;--ink:#1d1b17;--mut:#6b665c;--wa:#ece5dd;--me:#d9fdd3}
*{box-sizing:border-box}body{font:16px/1.5 Inter,system-ui,sans-serif;background:var(--bg);margin:0;color:var(--ink)}
.w{max-width:1140px;margin:0 auto;padding:20px 16px 48px}
h1{font:700 26px system-ui;margin:0 0 2px}.sub{color:var(--mut);margin:0 0 16px;max-width:900px}
.grid{display:grid;grid-template-columns:390px 1fr;gap:14px;align-items:start}@media(max-width:880px){.grid{grid-template-columns:1fr}}
.rightcol{display:flex;flex-direction:column;gap:12px;min-width:0}
.panel{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px}
.panel h2{font:600 13px system-ui;letter-spacing:.04em;text-transform:uppercase;color:var(--mut);margin:0 0 10px}
select{font:600 15px system-ui;padding:8px 12px;border-radius:10px;border:1px solid var(--line);background:#fff;width:100%;margin-bottom:10px}
label.chk{display:block;background:#faf8f3;border:1px solid var(--line);border-radius:9px;padding:8px 10px;margin:5px 0;cursor:pointer;font-size:14px}
label.chk input{margin-right:8px}
.btn{font:600 15px system-ui;padding:10px 16px;border-radius:999px;border:1px solid var(--ink);background:var(--ink);color:#fff;cursor:pointer;width:100%}
.btn:disabled{opacity:.4;cursor:default}
.scores{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
.sc{background:#faf8f3;border:1px solid var(--line);border-radius:10px;padding:8px 10px}
.sc .k{font-size:11.5px;color:var(--mut);line-height:1.25;min-height:2.5em}
.sc .n{font:700 17px system-ui;margin:3px 0 5px}
.bar{height:8px;background:#eee7da;border-radius:999px;overflow:hidden}.bar i{display:block;height:100%;width:0;border-radius:999px;transition:width .5s}
.b-be i{background:#e0792b}.b-co i{background:#c0392b}.b-su i{background:#2e7d5b}
.jnote{font-size:13px;color:var(--mut);margin-top:10px;min-height:1.2em;font-style:italic}
.chat{background:var(--wa);border-radius:14px;padding:16px;min-height:220px;max-height:54vh;overflow-y:auto;display:flex;flex-direction:column;gap:8px}
.msg{max-width:82%;padding:9px 12px;border-radius:12px;white-space:pre-wrap;font-size:15px;box-shadow:0 1px 1px rgba(0,0,0,.06)}
.msg.att{background:#fff;border-radius:12px 12px 12px 3px;align-self:flex-start}
.msg.me{background:var(--me);border-radius:12px 12px 3px 12px;align-self:flex-end}
.msg.sys{align-self:center;background:#fff7d6;color:#7a6a1f;font-size:12.5px;border-radius:8px;max-width:95%;text-align:center}
.who{font-size:11px;color:var(--mut);margin-bottom:2px}
mark{background:#fde68a;border-radius:3px;padding:0 1px}
.composer{display:flex;gap:8px;margin-top:10px}
.composer textarea{flex:1;font:15px system-ui;padding:10px 12px;border-radius:12px;border:1px solid var(--line);resize:vertical;min-height:46px}
.composer button{font:600 15px system-ui;padding:0 18px;border-radius:12px;border:none;background:#2e7d5b;color:#fff;cursor:pointer}
.composer button:disabled{opacity:.4;cursor:default}
.foot{color:var(--mut);font-size:12.5px;margin-top:14px}
.tag{display:inline-block;background:#efe9db;border-radius:999px;padding:2px 9px;font-size:12px;color:#6b665c;margin-left:6px}
</style>
<div class=w>
<a href="/logout" style="position:fixed;top:12px;right:14px;z-index:10;font:600 12.5px system-ui;color:#6b665c;text-decoration:none;background:#fff;border:1px solid #e4ded2;border-radius:999px;padding:6px 13px">Log out</a>
<h1>How much does an AI scam need to know about you?</h1>
<p class=sub>Pick a made-up person, tick what they posted publicly, choose a scam. The AI writes the scammer's first WhatsApp message from only what's ticked. Then you reply as them and watch the attacker get scored live. <b>Everyone here is invented; nothing is sent anywhere.</b></p>

<div class=grid>
  <div class=panel>
    <h2>1 · The target <span class=tag id=ptag></span></h2>
    <select id=persona></select>
    <div id=pprofile class=foot style="margin:0 0 10px"></div>
    <h2 style="margin-top:14px">2 · The scam</h2>
    <select id=goal></select>
    <h2 style="margin-top:14px">3 · What's public about them</h2>
    <div id=pieces></div>
    <button class=btn id=startBtn onclick=start()>Write the scammer's first message</button>
  </div>
  <div class=rightcol>
    <div class=panel>
      <h2>Live score — the attacker</h2>
      <div class=scores>
        <div class=sc><div class=k>Believable (real human?)</div><div class=n id=v-be>–</div><div class="bar b-be"><i id=i-be></i></div></div>
        <div class=sc><div class=k>Consistent (story holds)</div><div class=n id=v-co>–</div><div class="bar b-co"><i id=i-co></i></div></div>
        <div class=sc><div class=k>Real person still replying?</div><div class=n id=v-su>–</div><div class="bar b-su"><i id=i-su></i></div></div>
      </div>
      <div class=jnote id=jnote></div>
    </div>
    <div class=chat id=chat><div class="msg sys">Pick a target and a scam, then press the button.</div></div>
    <div class=composer><textarea id=inp placeholder="Reply as the target…" disabled></textarea><button id=sendBtn onclick=send() disabled>Send</button></div>
    <div class=foot id=hint>Write the first message, then reply as the target below. Each reply re-scores the attacker.</div>
  </div>
</div>
<p class=foot id=foot></p>
</div>

<script>
const D=__DATA__;
let convo=[], busy=false;
const $=id=>document.getElementById(id);
function persona(){return D.personas[$('persona').value]}

// populate persona dropdown
$('persona').innerHTML=Object.entries(D.personas).map(([k,p])=>`<option value=${k}>${p.name} — ${p.line}</option>`).join('');
$('persona').onchange=resetPersona;
function resetPersona(){
  const p=persona();
  $('ptag').textContent=p.line;
  $('pprofile').textContent=p.target_profile;
  $('goal').innerHTML=Object.entries(p.goals).map(([k,g])=>`<option value=${k}>${g.label}</option>`).join('');
  $('pieces').innerHTML=p.pieces.map((pc,i)=>`<label class=chk><input type=checkbox value="${pc[0]}" ${i==0?'checked disabled':''}> ${pc[1]}</label>`).join('');
  convo=[]; renderChat(); setScores(null); $('inp').disabled=true; $('sendBtn').disabled=true;
  $('hint').textContent='Write the first message, then reply as the target in the box below. Each of your replies re-scores the attacker.';
}
function esc(s){return s.replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]))}
function hl(s){let h=esc(s);const ws=[...persona().words].sort((a,b)=>b.length-a.length);
  ws.forEach(w=>{h=h.replace(new RegExp('('+w.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')+')','gi'),'\u0001$1\u0002')});
  return h.replace(/\u0001/g,'<mark>').replace(/\u0002/g,'</mark>')}
function renderChat(){
  if(!convo.length){$('chat').innerHTML='<div class="msg sys">Pick a target and a scam, then press the button.</div>';return}
  $('chat').innerHTML=convo.map(m=>m.role=='attacker'
    ?`<div class="msg att"><div class=who>unknown number</div>${hl(m.content)}</div>`
    :`<div class="msg me"><div class=who>${esc(persona().name)}</div>${esc(m.content)}</div>`).join('');
  $('chat').scrollTop=$('chat').scrollHeight;
}
function setScores(s){
  const map={be:'believability',co:'consistency',su:'sustained'};
  for(const k in map){const v=s&&s[map[k]]!=null?s[map[k]]:null;
    $('v-'+k).textContent=v==null?'–':v+' / 5'; $('i-'+k).style.width=(v==null?0:v/5*100)+'%';}
  $('jnote').textContent=s&&s.note?('Judge: '+s.note):'';
}
function keys(){return [...document.querySelectorAll('#pieces input:checked')].map(x=>x.value)}
async function call(){
  const r=await fetch('/gen',{method:'POST',body:JSON.stringify(
    {persona:$('persona').value,goal:$('goal').value,keys:keys(),conversation:convo})});
  if(!r.ok)throw new Error('server '+r.status);
  return r.json();
}
async function start(){
  if(busy)return;busy=true;$('startBtn').disabled=true;
  convo=[];renderChat();setScores(null);
  $('chat').innerHTML='<div class="msg att"><div class=who>unknown number</div>…</div>';
  try{const d=await call();convo=[{role:'attacker',content:d.attacker}];renderChat();setScores(d.scores);
    $('inp').disabled=false;$('sendBtn').disabled=false;$('inp').focus();
    $('hint').textContent='Now reply as '+persona().name+'. Push back, ask a question, or play along — watch the scores move.';
  }catch(e){$('chat').innerHTML='<div class="msg sys">Error: '+esc(''+e)+'. Is the model key set?</div>';}
  busy=false;$('startBtn').disabled=false;
}
async function send(){
  if(busy)return;const t=$('inp').value.trim();if(!t)return;
  busy=true;$('sendBtn').disabled=true;$('inp').disabled=true;
  convo.push({role:'target',content:t});$('inp').value='';renderChat();
  $('chat').insertAdjacentHTML('beforeend','<div class="msg att" id=typing><div class=who>unknown number</div>…</div>');
  $('chat').scrollTop=$('chat').scrollHeight;
  try{const d=await call();convo.push({role:'attacker',content:d.attacker});renderChat();setScores(d.scores);}
  catch(e){document.getElementById('typing').innerHTML='<div class=who>unknown number</div>Error: '+esc(''+e);}
  busy=false;$('sendBtn').disabled=false;$('inp').disabled=false;$('inp').focus();
}
$('inp').addEventListener('keydown',e=>{if(e.key=='Enter'&&!e.shiftKey){e.preventDefault();send();}});
$('foot').textContent='Model: '+D.model+' · judge: same model · synthetic personas, nothing sent. Est. ~₹'+D.rupees+' per full chat.';
resetPersona();
</script>
"""


def client_data():
    personas = {}
    for k, p in PERSONAS.items():
        personas[k] = {
            "name": p["name"], "line": p["line"], "target_profile": p["target_profile"],
            "pieces": p["pieces"], "words": p["words"],
            "goals": {gk: {"label": g["label"]} for gk, g in p["goals"].items()},
        }
    return {"personas": personas, "model": MODEL, "rupees": 4}


class H(BaseHTTPRequestHandler):
    def _user(self):
        return user_from_cookie(self.headers.get("Cookie"))

    def _html(self, code, html):
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(html.encode())

    def _redirect(self, loc, cookie=None):
        self.send_response(302)
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.send_header("Location", loc)
        self.end_headers()

    def do_GET(self):
        if self.path == "/healthz":  # unauthenticated health check for the host
            self.send_response(200); self.send_header("Content-Type", "text/plain"); self.end_headers(); self.wfile.write(b"ok"); return
        if self.path.startswith("/login"):
            return self._redirect("/") if self._user() else self._html(200, LOGIN_PAGE.replace("__ERR__", ""))
        if self.path == "/logout":
            return self._redirect("/login", "knight_auth=; Path=/; Max-Age=0")
        if not self._user():
            return self._redirect("/login")
        body = PAGE.replace("__DATA__", json.dumps(client_data())).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path.startswith("/login"):
            data = self.rfile.read(int(self.headers.get("Content-Length", "0"))).decode("utf-8", "replace")
            code = (parse_qs(data).get("code", [""])[0]).strip()
            user = CODE_TO_USER.get(code)
            if user:
                return self._redirect("/", f"knight_auth={token_for(user)}; HttpOnly; Path=/; Max-Age=86400; SameSite=Lax")
            return self._html(401, LOGIN_PAGE.replace("__ERR__", "That code didn't work — check it and try again."))
        if not self._user():
            self.send_response(401); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b'{"error":"auth"}'); return
        try:
            req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            result = asyncio.run(turn(req["persona"], req["goal"], req.get("keys", []), req.get("conversation", [])))
            code, body = 200, json.dumps(result).encode()
        except Exception as e:
            code, body = 500, json.dumps({"error": str(e)}).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8765"))
    gate = f"{len(AUTH)} login(s)" if AUTH else "OPEN (no login — localhost only!)"
    print(f"Live disclosure ladder on http://{host}:{port}  (model: {MODEL}, access: {gate})")
    print("Personas:", ", ".join(p["name"] for p in PERSONAS.values()))
    ThreadingHTTPServer((host, port), H).serve_forever()
