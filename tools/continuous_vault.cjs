// The immutable pre-month book uses the same authenticated format; plaintext stays in RUNNER_TEMP.
const fs=require('node:fs'),crypto=require('node:crypto'),z=require('node:zlib');
const [mode,src,dst,stamp]=process.argv.slice(2);
if(!['open','seal'].includes(mode)||!/^\d{4}-\d\d-\d\dT/.test(stamp))throw Error('bad vault request');
const key=Buffer.from(process.env.MONTH_VAULT_KEY||'','base64');if(key.length!==32)throw Error('vault unavailable');
if(mode==='seal')require('./phase_backup.cjs')(src,dst,key,stamp);
else{
 const b=fs.readFileSync(src),d=crypto.createDecipheriv('aes-256-gcm',key,b.subarray(0,12));
 d.setAAD(Buffer.from('legacy-paper-state/v1/'+stamp));d.setAuthTag(b.subarray(12,28));
 const raw=z.gunzipSync(Buffer.concat([d.update(b.subarray(28)),d.final()]));
 if(JSON.parse(raw).updated_at!==stamp)throw Error('ledger clock mismatch');
 fs.writeFileSync(dst,raw,{flag:'wx',mode:0o600});
}
