const fs=require('node:fs');
const root='/dev/shm/show-voice-'+process.getuid();
const key='agent:voice:echo-show-5';
module.exports={id:'show-voice-audio',name:'Show Voice Audio',register(api){
 api.on('before_model_request',(e,c)=>{
  if(c.agentId!=='voice'||c.sessionKey!==key||e.requestKind!=='turn')return;
  const p=structuredClone(e.payload);
  if(!Array.isArray(p.input))return;
  const u=p.input.findLast(x=>x.role==='user');if(!u)return;
  const match=JSON.stringify(u.content).match(/SHOWWAV_([a-f0-9]{32})/);if(!match)return;
  const file=root+'/'+match[1];
  if(!fs.existsSync(file))return;
  if(e.runtime!=='embedded'||!String(e.model).includes('gpt-6.3-astra')||!Array.isArray(u.content))throw Error('Show audio: wrong runtime');
  const st=fs.lstatSync(file);if(!st.isFile()||st.uid!==process.getuid()||st.size>65*32000+44||Date.now()-st.mtimeMs>120000)throw Error('Show audio expired');
  const wav=fs.readFileSync(file);if(wav.toString('ascii',0,4)!=='RIFF')throw Error('Invalid WAV');
  const part=u.content.find(x=>typeof x.text==='string'&&x.text.includes(match[0]));if(!part)throw Error('Missing audio marker');
  part.text=part.text.replace(/SHOWWAV_[a-f0-9]{32}[^\n]*/, 'Aktuelle Nutzerfrage als Audio vom Echo Show. Auf Deutsch knapp antworten. Nutze bei Bedarf deine Werkzeuge. Bei Unklarheit nachfragen.');
  u.content.push({type:'input_audio',audio_url:'data:audio/wav;base64,'+wav.toString('base64')});
  fs.writeFileSync(file+'.seen',String(p.tools?.length??0),{mode:0o600});return {payload:p};
 });
}};
