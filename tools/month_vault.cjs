// Only the report is public. Immutable source inputs are authenticated and encrypted;
// the deployment job never needs the vault key or the original trading ledger.
const fs=require('node:fs'), path=require('node:path'), crypto=require('node:crypto'), z=require('node:zlib');
function entries(dir){
  return fs.readdirSync(dir,{withFileTypes:true}).flatMap(d=>{
    const p=path.join(dir,d.name);
    if(d.isSymbolicLink()) throw Error('unexpected symbolic link');
    return d.isDirectory()?entries(p):[p];
  });
}
function check(name){
  if(!/^(archive\/kx\d{8}\.json\.gz|evidence\/(chains|opening|vendor)\/\d{4}-\d{2}-\d{2}\/[A-Z0-9-]+(?:daily)?\.json|evidence\/frozen\/[\d-]+\/[a-f0-9]+\/[\d-]+\.json)$/.test(name))
    throw Error('unexpected evidence path: '+name);
}
function crypt(dir,op,key){
  if(key.length!==32)throw Error('expected a 256-bit vault key');
  const vault=path.join(dir,'vault');
  function decode(p,name){
    const payload=fs.readFileSync(p), dec=crypto.createDecipheriv('aes-256-gcm',key,payload.subarray(0,12));
    dec.setAAD(Buffer.from(name));dec.setAuthTag(payload.subarray(12,28));
    return z.gunzipSync(Buffer.concat([dec.update(payload.subarray(28)),dec.final()]));
  }
  if(op==='unpack'){
    for(const p of entries(vault)){
      const file=path.relative(vault,p).split(path.sep).join('/');
      if(!file.endsWith('.bin'))throw Error('unexpected vault file');
      const name=file.slice(0,-4);check(name);
      const target=path.join(dir,name), bytes=decode(p,name);
      fs.mkdirSync(path.dirname(target),{recursive:true});
      if(fs.existsSync(target)){
        if(!bytes.equals(fs.readFileSync(target)))throw Error('conflicting evidence');
      }else fs.writeFileSync(target,bytes,{flag:'wx'});
    }
  }else if(op==='pack'){
    for(const sub of ['archive','evidence'])for(const p of entries(path.join(dir,sub))){
      const name=path.relative(dir,p).split(path.sep).join('/');check(name);
      const target=path.join(vault,name+'.bin'),bytes=fs.readFileSync(p);
      if(fs.existsSync(target)){
        if(!decode(target,name).equals(bytes))throw Error('refusing to revise evidence');
        continue;
      }
      const iv=crypto.randomBytes(12),enc=crypto.createCipheriv('aes-256-gcm',key,iv);
      enc.setAAD(Buffer.from(name));
      const body=Buffer.concat([enc.update(z.gzipSync(bytes)),enc.final()]);
      fs.mkdirSync(path.dirname(target),{recursive:true});
      fs.writeFileSync(target,Buffer.concat([iv,enc.getAuthTag(),body]),{flag:'wx'});
    }
  }else throw Error('unknown task');
}
if(require.main===module)crypt(path.resolve(process.argv[3]),process.argv[2],Buffer.from(process.env.MONTH_VAULT_KEY||'','base64'));
module.exports={crypt};
