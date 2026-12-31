const origin='https://skaycripto-api-staging.up.railway.app';
const paths=Object.freeze({health:'/health',network:'/sepolia/status',shield:'/beta/shield',block:'/v1/blocks/latest'});
const headers={'Cache-Control':'no-store','Content-Type':'application/json; charset=utf-8','X-Content-Type-Options':'nosniff'};
function reply(value,status=200){return new Response(JSON.stringify(value),{status,headers})}
async function proxy(request,key){
 if(request.method!=='GET')return reply({error:'method_not_allowed'},405);
 if(!Object.hasOwn(paths,key))return reply({error:'not_found'},404);
 try{const r=await fetch(origin+paths[key],{method:'GET',headers:{Accept:'application/json'},redirect:'error',signal:AbortSignal.timeout(9000)});
 if(!r.ok)return reply({error:'upstream_unavailable',status:r.status},502);
 const raw=await r.text();if(raw.length>65536)return reply({error:'response_too_large'},502);
 const d=JSON.parse(raw);if(!d||typeof d!=='object'||Array.isArray(d))return reply({error:'invalid_response'},502);
 const keys={health:['status','mode','version'],network:['connected','chain_id','read_only','block_number','network','checked_at'],shield:['mode','algorithms','valid','tamper_rejected','replay_rejected','broadcast','real_funds'],block:['number','block_number','hash','block_hash','chain_id','read_only']}[key];
 return reply(Object.fromEntries(keys.filter(k=>Object.hasOwn(d,k)).map(k=>[k,d[k]])));
 }catch{return reply({error:'upstream_unavailable'},502)}
}
