const fs=require('node:fs'),assert=require('node:assert/strict'),crypto=require('node:crypto');
let hook;require('./plugin/index.js').register({on:(name,fn)=>{assert.equal(name,'before_model_request');hook=fn}});
const root='/dev/shm/show-voice-'+process.getuid();fs.mkdirSync(root,{recursive:true,mode:0o700});
const id=crypto.randomBytes(16).toString('hex'),file=root+'/'+id;
const ctx={agentId:'voice',sessionKey:'agent:voice:echo-show-5'};
const e={runtime:'embedded',model:'gpt-6.3-astra',requestKind:'turn',payload:{tools:[{name:'test'}],input:[{role:'user',content:[{type:'input_text',text:'SHOWWAV_'+id+' TEST'}]}]}};
fs.writeFileSync(file,'RIFFfixture',{flag:'wx',mode:0o600});
try {
 assert.equal(hook(e,{...ctx,sessionKey:'other'}),undefined);
 const p=hook(e,ctx).payload;assert.deepEqual(p.tools,e.payload.tools);
 assert.equal(p.input[0].content[1].type,'input_audio');assert(!JSON.stringify(p).includes(id));
 fs.truncateSync(file,65*32000+44);
 assert.equal(Buffer.from(hook(e,ctx).payload.input[0].content[1].audio_url.split(',')[1],'base64').length,65*32000+44);
 fs.truncateSync(file,65*32000+45);assert.throws(()=>hook(e,ctx),/expired/);
 assert.equal(fs.readFileSync(file+'.seen','utf8'),'1');console.log('Audio hook OK');
} finally {for(const f of [file,file+'.seen'])if(fs.existsSync(f))fs.unlinkSync(f)}
