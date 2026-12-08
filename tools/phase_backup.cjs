// Private, immutable archive of the old application state. Never uploaded to Pages.
const fs=require('node:fs'),z=require('node:zlib'),c=require('node:crypto');
function save(src,target,key,stamp){
  if(key.length!==32)throw Error('expected 256-bit key');
  const raw=fs.readFileSync(src);
  if(JSON.parse(raw).updated_at!==stamp)throw Error('legacy state differs from the confirmed close');
  const aad=Buffer.from('legacy-paper-state/v1/'+stamp);
  if(!fs.existsSync(target)){
    const iv=c.randomBytes(12),enc=c.createCipheriv('aes-256-gcm',key,iv);enc.setAAD(aad);
    const body=Buffer.concat([enc.update(z.gzipSync(raw)),enc.final()]);
    fs.writeFileSync(target,Buffer.concat([iv,enc.getAuthTag(),body]),{flag:'wx'});
  }
  const out=fs.readFileSync(target),dec=c.createDecipheriv('aes-256-gcm',key,out.subarray(0,12));
  dec.setAAD(aad);dec.setAuthTag(out.subarray(12,28));
  if(!z.gunzipSync(Buffer.concat([dec.update(out.subarray(28)),dec.final()])).equals(raw))throw Error('legacy state archive mismatch');
}
if(require.main===module)save(process.argv[2],process.argv[3],Buffer.from(process.env.MONTH_VAULT_KEY||'','base64'),process.argv[4]);
module.exports=save;
