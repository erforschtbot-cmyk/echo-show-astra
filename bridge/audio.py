import json,time,socket,socketserver,threading,logging
cache={}; guard=threading.Lock()
def discard(peer,stamp):
 with guard:
  if cache.get(peer,(None,))[0]==stamp:cache.pop(peer,None)
def put(peer,text,pcm):
 stamp=time.monotonic()
 with guard:
  if len(cache)>=12: cache.clear()
  cache[peer]=(stamp,text.strip(),pcm)
 t=threading.Timer(15,discard,(peer,stamp));t.daemon=True;t.start()
def take(peer,text):
 with guard: rec=cache.pop(peer,None)
 if rec and text and rec[1]==text.strip() and time.monotonic()-rec[0]<15:return rec[2]
def frame(r):
 line=r.readline(4097)
 if not line.endswith(b'\n'):raise ValueError()
 h=json.loads(line);n=h.get('data_length',0);p=h.get('payload_length',0)
 if not (0<=n<=65536 and 0<=p<=65536):raise ValueError()
 d=r.read(n);pcm=r.read(p)
 if len(d)!=n or len(pcm)!=p:raise ValueError()
 return h['type'],json.loads(d) if n else h.get('data',{}),pcm,line+d+pcm
class STT(socketserver.StreamRequestHandler):
 timeout=10
 def handle(self):
  peer=self.client_address[0];take(peer,'');buf=bytearray();start=time.monotonic()
  try:
   with socket.create_connection(('127.0.0.1',10302),10) as s,s.makefile('rb') as r:
    for i in range(4096):
     typ,d,p,raw=frame(self.rfile)
     if typ not in ('transcribe','audio-start','audio-chunk','audio-stop') or time.monotonic()-start>20:return
     if typ=='audio-chunk':
      if (d.get('rate'),d.get('width'),d.get('channels'))!=(16000,2,1):return
      buf.extend(p)
      if len(buf)>32000*65:return
     s.sendall(raw)
     if typ=='audio-stop':break
    else:return
    for _ in range(12):
     typ,d,p,raw=frame(r)
     if typ=='transcript' and d.get('text') and buf:put(peer,d['text'],bytes(buf))
     self.wfile.write(raw)
     if typ in ('transcript','error'):return
  except Exception as ex:logging.warning('stt %s',type(ex).__name__)
class Listener(socketserver.ThreadingTCPServer):
 allow_reuse_address=True
 daemon_threads=True
