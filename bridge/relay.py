"""One-device TECHO5 chat relay. Gateway owner token never leaves this host.

Fast path: the same local smart-home resolver the XiaoZhi devices use
(`alexa-direct/smarthome_cli.py`). It writes device datapoints directly, with no
Alexa round trip and no agent. Anything it cannot resolve goes to the agent.
"""
import hmac, json, logging, os, pathlib, re, ssl, subprocess, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CFG = pathlib.Path.home() / '.config/echo-dot-jarvis/proxy.json'
GATEWAY = pathlib.Path.home() / '.openclaw/openclaw.json'
LAT = pathlib.Path.home() / '.local/state/echo-dot-relay/latency.jsonl'
LIMIT = 256 * 1024
lock = threading.BoundedSemaphore(1)

SMARTHOME_DIR = os.environ.get(
    'JARVIS_SMARTHOME_DIR', str(pathlib.Path.home() / '.local/share/alexa-direct'))
SMARTHOME_CLI = os.path.join(SMARTHOME_DIR, 'smarthome_cli.py')
SMARTHOME_PY = os.environ.get(
    'JARVIS_SMARTHOME_PY',
    str(pathlib.Path.home() / '.local/share/jarvis-realtime-bridge/.venv/bin/python'))


def lat(ev, **kw):
    """Append one timestamped stage to the latency log. Never logs speech text."""
    try:
        LAT.parent.mkdir(parents=True, exist_ok=True)
        rec = {'t': round(time.time(), 6), 'ev': ev}
        rec.update(kw)
        with open(LAT, 'a') as f:
            f.write(json.dumps(rec) + '\n')
    except Exception:
        pass


def gateway_auth():
    c = json.loads(GATEWAY.read_text())
    token = c['gateway']['auth']['token']
    if isinstance(token, dict):
        provider = c['secrets']['providers'][token['provider']]
        if token['source'] != 'file':
            raise RuntimeError('unsupported credential source')
        v = json.loads(pathlib.Path(provider['path']).expanduser().read_text())
        for bit in token['id'].strip('/').split('/'):
            v = v[bit]
        token = v
    ctx = ssl.create_default_context(cafile=c['gateway']['tls']['certPath'])
    return token, ctx


def uncertain(r):
    return (not r or r.get('ok') or r.get('failed') or r.get('datapoint') or
            str(r.get('reason') or '').startswith('fehler:'))

def local_smarthome(text, assistant=None):
    """Resolve and execute a command with the shared local resolver.

    Returns (spoken_text, result) when it succeeded, else (None, result|None).
    """
    if not text or len(text) > 500:
        return None, None
    env = dict(os.environ)
    env['PYTHONPATH'] = SMARTHOME_DIR
    # Stable id per speaking device, so "Licht an" knows its room. Configured by
    # token in proxy.json; no network address is handed to the resolver.
    if assistant:
        env['OPENCLAW_VOICE_DEVICE_ID'] = assistant
    started = time.time()
    lat('local_start')
    try:
        raw = subprocess.run([SMARTHOME_PY, SMARTHOME_CLI, text], capture_output=True,
                             text=True, timeout=8, env=env).stdout.strip()
    except Exception as exc:
        lat('local_error', err=type(exc).__name__)
        return None, None
    finally:
        lat('local_end', seconds=round(time.time() - started, 3))
    line = raw.splitlines()[-1] if raw else ''
    try:
        result = json.loads(line)
    except Exception:
        return None, None
    if not isinstance(result, dict):
        return None, None
    if result.get('ok') is True:
        spoken = result.get('confirmation') or result.get('answer')
        if spoken:
            return spoken, result
    return None, result


def identify_device(cfg, authorization):
    """Only a unique per-device bearer token establishes the assistant ID."""
    tokens = cfg.get('device_tokens')
    if not isinstance(tokens, dict) or not authorization.isascii():
        return None
    seen = set()
    matched = None
    for device, token in tokens.items():
        if (not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}', device)
                or not isinstance(token, str) or not re.fullmatch(r'[A-Za-z0-9_-]{43,128}', token)
                or token in seen):
            return None
        seen.add(token)
        if hmac.compare_digest(authorization, 'Bearer ' + token):
            matched = device
    return matched


import audio, sys
sys.path.insert(0, SMARTHOME_DIR)
import deviceindex

def fast(text):
    t=' '.join(text.casefold().strip(' .!').split())
    if re.search(r'\b(nicht|kein\w*|oder|wenn|und|später|morgen|warum|wie|ist|sind|ob|in \d+)\b',t):return False
    m=re.fullmatch(r'(?:bitte )?(?:(schalt[e]?|mach[e]?|knips[e]?) )?(?:(?:den|die|das) )?([\w -]+?) (an|aus|ein)(?: bitte)?',t)
    if m:
        name=m[2].strip()
        entry=(deviceindex.load() or {}).get('by_name',{}).get(name)
        return bool((entry and not entry.get('broken') and entry.get('caps',{}).get('onoff')) or name=='licht' or re.fullmatch(r'licht im [\w-]+',name))
    return bool(re.fullmatch(r'(?:bitte )?(?:dimme?|stelle?|setze?) (?:das |die |den )?[\w -]+ auf \d+(?:[.,]\d+)? *(?:%|prozent|grad)',t))

class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def log_message(self, fmt, *args):
        pass

    def reply(self, status, data):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        lat('reply', status=status)

    def completion(self, text):
        return {'id': 'local-home', 'object': 'chat.completion',
                'choices': [{'index': 0,
                             'message': {'role': 'assistant', 'content': text},
                             'finish_reason': 'stop'}]}

    def do_POST(self):
        cfg = json.loads(CFG.read_text())
        if self.path != '/v1/chat/completions':
            return self.reply(404, {'error': 'not found'})
        headers = self.headers.get_all('Authorization', [])
        assistant = identify_device(cfg, headers[0]) if len(headers) == 1 else None
        if assistant != 'echo-show-5':
            return self.reply(401, {'error': 'unauthorized'})
        try:
            n = int(self.headers.get('Content-Length', '0'))
            if not 0 < n <= LIMIT:
                return self.reply(413, {'error': 'body size'})
            data = json.loads(self.rfile.read(n))
            messages = data.get('messages')
            if not isinstance(messages, list) or not 1 <= len(messages) <= 100:
                raise ValueError('messages')
            if data.get('stream'):
                raise ValueError('streaming not supported')
        except (ValueError, TypeError, AttributeError):
            return self.reply(400, {'error': 'invalid request'})

        lat('request')
        text = ''
        for m in reversed(messages):
            if isinstance(m, dict) and m.get('role') == 'user' and isinstance(m.get('content'), str):
                text = m['content']
                break

        current=messages[-1].get('role')=='user'
        pcm=audio.take(self.client_address[0],text) if current else None
        if current:
            if not pcm:return self.reply(200,self.completion('Die Aufnahme fehlt. Bitte wiederhole es.'))
            if fast(text):
                spoken,result=local_smarthome(text,assistant=assistant)
                if spoken:
                    logging.info('local switch answered')
                    return self.reply(200,self.completion(spoken))
                if uncertain(result):return self.reply(200,self.completion('Der Schaltstatus ist unklar. Ich wiederhole den Auftrag nicht.'))
        elif messages[-1].get('role')!='tool':
            return self.reply(400,{'error':'expected tool result'})
        if not lock.acquire(False):return self.reply(429,{'error':'voice turn already running'})
        start=time.monotonic()
        try:
            import device_tools
            out=device_tools.route(gateway_auth,pcm,text,data)
            logging.info('show voice %s tools=%d %.2fs','audio' if current else 'result',len(data.get('tools') or []),time.monotonic()-start)
        except Exception as exc:
            logging.warning('voice failed %s status=%s',type(exc).__name__,getattr(exc,'code','-'))
            out=self.completion('Keine sichere Antwort von Voice. Bitte prüfe den Status vor einer Wiederholung.')
        finally:lock.release()
        return self.reply(200,out)


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(message)s')
    cfg = json.loads(CFG.read_text())
    bind=os.environ.get('SHOW_BIND','127.0.0.1')
    stt=audio.Listener((bind,10314),audio.STT)
    threading.Thread(target=stt.serve_forever,daemon=True).start()
    ThreadingHTTPServer((bind,18794), Handler).serve_forever()
