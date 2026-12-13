import time,json,re,logging,voice_session,copy
pending=None

def route(auth,pcm,text,data):
 global pending
 tools=[];names={};now=time.monotonic()
 for spec in data.get('tools') or []:
  fn=spec['function'];name=fn['name']
  if spec['type']!='function' or not re.fullmatch('[a-zA-Z0-9_-]{1,59}',name):raise ValueError('tool schema')
  alias='echo_'+name
  if alias in names:raise ValueError('duplicate tool')
  names[alias]=name
  tools.append({'type':'function','function':dict(fn,name=alias,description='Echo Show 5: '+fn.get('description',''))})
 used=set();history=[]
 if pcm:
  if pending and now<pending[0]:raise ValueError('pending device result')
  pending=None
  out=voice_session.call(auth,pcm,text,tools)
 else:
  if not pending or now>pending[0]:raise ValueError('no pending call')
  _,history,expected,used,allowed=pending
  if names.keys()-allowed:raise ValueError('changed tools')
  results=[]
  for msg in reversed(data['messages']):
   if msg.get('role')!='tool':break
   results.append(msg)
  if len(results)!=len(expected) or {m['tool_call_id'] for m in results}!=expected.keys():raise ValueError('unexpected result')
  for m in reversed(results):
   alias=expected[m['tool_call_id']]
   if m.get('name') not in (None,'',alias[5:]):raise ValueError('wrong result')
   history.append(dict(role='tool',tool_call_id=m['tool_call_id'],name=alias,content=m.get('content') or ''))
  pending=None
  logging.info('echo results %d',len(results))
  out=voice_session.request(auth,history,tools)
 msg=out['choices'][0]['message'];calls=msg.get('tool_calls') or []
 if not calls:
  if not (msg.get('content') or '').strip() or msg['content'].strip()=='KEIN_AUDIO':raise ValueError('empty')
  return out
 expected={};history.append(copy.deepcopy(msg))
 for c in calls:
  fn=c['function'];alias=fn['name'];args=json.loads(fn['arguments']);cid=c['id']
  if not isinstance(args,dict) or not cid or cid in expected or alias not in names or c['type']!='function':raise ValueError('invalid call')
  sig=(alias,json.dumps(args,sort_keys=True))
  if sig in used or len(used)>=12:raise ValueError('repeated call')
  used.add(sig);expected[cid]=alias;fn['name']=names[alias]
 pending=(time.monotonic()+60,history,expected,used,set(names))
 logging.info('echo calls %s',list(expected.values()))
 msg['content']='';return out
