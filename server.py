import os,json,sqlite3,secrets,re
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse,parse_qs
DB=os.environ.get('DB_PATH','hospital.db')
def db():
 c=sqlite3.connect(DB,timeout=15);c.execute('create table if not exists rooms (code text primary key, data text not null)');return c
class Handler(BaseHTTPRequestHandler):
 def reply(self,n,v):
  b=json.dumps(v,ensure_ascii=False).encode();self.send_response(n);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(b)
 def do_GET(self):
  u=urlparse(self.path)
  if u.path=='/':
   b=Path(__file__).with_name('index.html').read_bytes();self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.end_headers();self.wfile.write(b);return
  if u.path!='/api':return self.reply(404,{})
  code=parse_qs(u.query).get('room',[''])[0]
  with db() as c:r=c.execute('select data from rooms where code=?',(code,)).fetchone()
  self.reply(200,json.loads(r[0])) if r else self.reply(404,{'error':'병원 코드 없음'})
 def do_POST(self):
  try:
   n=int(self.headers.get('Content-Length',0));assert 0<n<1000000
   x=json.loads(self.rfile.read(n));op=x['op']
   with db() as c:
    c.execute('begin immediate')
    if op=='create':
     code=secrets.token_hex(8);c.execute('insert into rooms values (?,?)',(code,'[]'));c.commit();return self.reply(200,{'room':code})
    code=x['room'];r=c.execute('select data from rooms where code=?',(code,)).fetchone();assert r
    a=json.loads(r[0]);role=x['role'];assert role in ['간호사','의사','원무과'];p=x['patient'];assert re.fullmatch('[a-zA-Z0-9]+',p['id'])
    old=next((v for v in a if v['id']==p['id']),None)
    if op=='register':
     assert role=='원무과' and old is None and len(p['info'])==8;p['records']=[];p['state']='in';a.append(p)
    elif op=='discharge':
     assert role=='원무과' and old and old['state']=='in';old['state']='out';old['discharge']=p['discharge']
    elif op=='record':
     assert old and old['state']=='in';r=p['record'];assert role!='원무과' and (r['tab']=='의사처방')==(role=='의사');assert isinstance(r['values'],list);r['nurse']=str(x['name'])[:60]+' ('+role+')';old['records'].append(r)
    else:raise ValueError()
    c.execute('update rooms set data=? where code=?',(json.dumps(a,ensure_ascii=False),code));c.commit()
   self.reply(200,a)
  except Exception:self.reply(400,{'error':'저장 실패: 권한 또는 입력 내용을 확인하세요.'})
class ChatHandler(Handler):
 def do_GET(self):
  u=urlparse(self.path)
  if u.path!='/chat':
   return super().do_GET()
  code=parse_qs(u.query).get('room',[''])[0]
  with db() as c:
   if not c.execute('select 1 from rooms where code=?',(code,)).fetchone():
    return self.reply(404,{'error':'병원 없음'})
   c.execute('create table if not exists chat (id integer primary key, room text, name text, role text, target text, message text)')
   rows=c.execute('select name,role,target,message from chat where room=? order by id desc limit 100',(code,)).fetchall()
  self.reply(200,[dict(zip(['name','role','target','message'],r)) for r in reversed(rows)])

 def do_POST(self):
  if urlparse(self.path).path!='/chat':
   return super().do_POST()
  try:
   n=int(self.headers.get('Content-Length',0))
   assert 0<n<16000
   x=json.loads(self.rfile.read(n))
   assert x['role'] in ['의사','간호사','원무과']
   assert x['target'] in ['전체','의사','간호사','원무과']
   message=str(x['message']).strip()[:1000]
   assert message
   with db() as c:
    assert c.execute('select 1 from rooms where code=?',(x['room'],)).fetchone()
    c.execute('create table if not exists chat (id integer primary key, room text, name text, role text, target text, message text)')
    c.execute('insert into chat(room,name,role,target,message) values(?,?,?,?,?)',(x['room'],str(x['name'])[:60],x['role'],x['target'],message))
   self.reply(200,{'ok':True})
  except Exception:
   self.reply(400,{'error':'메시지 전송 실패'})

if __name__=='__main__':
 ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('PORT',8080))),ChatHandler).serve_forever()
