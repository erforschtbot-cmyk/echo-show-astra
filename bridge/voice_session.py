import os,pathlib,uuid,wave,json,urllib.request,logging,threading
KEY='agent:voice:echo-show-5'
MODEL='openai/gpt-6.3-astra'
def call(auth,pcm,text,tools=None):
 root=pathlib.Path('/dev/shm')/('show-voice-'+str(os.getuid()));root.mkdir(mode=0o700,exist_ok=True)
 if root.is_symlink() or root.stat().st_uid!=os.getuid() or root.stat().st_mode&0o077:raise ValueError('unsafe audio path')
 code=uuid.uuid4().hex;f=root/code;seen=root/(code+'.seen')
 def clean():
  for p in (f,seen):p.unlink(missing_ok=True)
 timer=threading.Timer(125,clean);timer.daemon=True;timer.start()
 try:
  with f.open('xb') as data,wave.open(data,'wb') as w:w.setparams((1,2,16000,0,'NONE','NONE'));w.writeframes(pcm)
  prompt='SHOWWAV_'+code+' Ohne Audio nichts ausführen, nur KEIN_AUDIO antworten. Vorläufige Mitschrift: '+json.dumps(text[:500],ensure_ascii=False)
  out=request(auth,[{'role':'user','content':prompt}],tools)
  logging.info('voice audio hook=%s',seen.read_text() if seen.exists() else 'missing')
  if not seen.exists():raise ValueError('no audio hook')
  return out
 finally:timer.cancel();clean()

def request(auth,messages,tools):
  token,ctx=auth();headers={'Authorization':'Bearer '+token,'Content-Type':'application/json','x-openclaw-session-key':KEY,'x-openclaw-model':MODEL}
  body={'model':'openclaw/voice','stream':False,'messages':messages}
  if tools:body['tools']=tools
  req=urllib.request.Request('https://127.0.0.1:18789/v1/chat/completions',data=json.dumps(body).encode(),headers=headers)
  with urllib.request.urlopen(req,context=ctx,timeout=105) as res:out=json.load(res)
  return out
