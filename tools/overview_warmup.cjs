// Market evidence stays sealed in the public repository, separate from all account keys.
const fs=require('node:fs'),crypto=require('node:crypto'),path=require('node:path'),cp=require('node:child_process');
const root=path.join(__dirname,'..'),sealed=path.join(root,'data','overview-history-v1.enc'),cache=path.join(root,'state','overview-history-v1.json.gz');
const aad=Buffer.from('reviewed-overview/ohlc/v1');
if(process.argv[2]==='seal'){
  if(fs.existsSync(sealed))throw Error('Refusing to replace existing sealed research seed');
  const repo='Sukima17/metals-momentum-monitor', name='OVERVIEW_WARMUP_KEY_V1';
  const list=cp.execFileSync('gh',['secret','list','-R',repo,'--json','name'],{encoding:'utf8'});
  if(JSON.parse(list).some(s=>s.name===name))throw Error('Research key already exists');
  const input=fs.readFileSync(cache),key=crypto.randomBytes(32),iv=crypto.randomBytes(12);
  const c=crypto.createCipheriv('aes-256-gcm',key,iv);c.setAAD(aad);const body=Buffer.concat([c.update(input),c.final()]);
  fs.writeFileSync(sealed,Buffer.concat([iv,c.getAuthTag(),body]),{flag:'wx'});
  cp.execFileSync('gh',['secret','set',name,'-R',repo],{input:key.toString('hex')});
}else{
  const blob=fs.readFileSync(sealed),key=Buffer.from(process.env.OVERVIEW_WARMUP_KEY||'','hex');
  const d=crypto.createDecipheriv('aes-256-gcm',key,blob.subarray(0,12));d.setAAD(aad);d.setAuthTag(blob.subarray(12,28));
  const bytes=Buffer.concat([d.update(blob.subarray(28)),d.final()]);fs.mkdirSync(path.dirname(cache),{recursive:true});fs.writeFileSync(cache,bytes);
}
