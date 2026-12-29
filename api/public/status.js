"use strict";
const $=id=>document.getElementById(id);
const EXPLAIN="Selecciona Sepolia en MetaMask. Solo se firma un mensaje de acceso, nunca una transacción.";
let token=null, wallet=null, provider=null, bound=false, generation=0;
const say=text=>{$("wallet-message").textContent=text;};
function mark(id,text,good){const e=$(id);e.textContent=text;e.className=good?"good":"bad";}
async function call(path,body,access){
  const opts={cache:"no-store",credentials:"omit",headers:{}};
  if(body!==undefined){opts.method="POST";opts.headers["Content-Type"]="application/json";opts.body=JSON.stringify(body);}
  if(access)opts.headers.Authorization="Bearer "+access;
  const res=await fetch(path,opts);
  if(!res.ok)throw new Error("Solicitud rechazada (HTTP "+res.status+").");
  return res.json();
}
async function load(){
  $("refresh").disabled=true;
  try{
    const d=await call("/v1/public/status");
    mark("api","Online",true);$("version").textContent="FastAPI · v"+d.version;
    mark("network",d.connected?"Conectada":"Sin verificar",d.connected);
    $("block").textContent=d.connected?Number(d.block_number).toLocaleString("es-MX"):"—";
    $("checked").textContent=new Date(d.checked_at*1000).toLocaleString("es-MX");
  }catch(e){mark("api","No disponible",false);mark("network","Sin verificar",false);$("block").textContent="—";$("checked").textContent="No se pudo consultar";}
  finally{$("refresh").disabled=false;}
}
function clear(){generation++;token=null;wallet=null;$("wallet").textContent="Sin conectar";mark("session","No autenticada",false);$("connect").hidden=false;$("logout").hidden=true;$("copy-personal").hidden=true;}
async function invalidate(message){
  const old=token;clear();say(message);
  if(old){try{await call("/v1/siwe/logout",{},old);}catch(e){/* expires automatically */}}
}
async function connect(){
  const g=++generation;
  $("connect").disabled=true;
  try{
    provider=window.ethereum;
    if(Array.isArray(provider?.providers))provider=provider.providers.find(p=>p.isMetaMask)||provider;
    if(!provider||!provider.isMetaMask||typeof provider.request!=="function")throw new Error("No se detectó MetaMask. Abre esta página desde la extensión o su navegador móvil.");
    const accounts=await provider.request({method:"eth_requestAccounts"});
    if(!Array.isArray(accounts)||!/^0x[0-9a-fA-F]{40}$/.test(accounts[0]||""))throw new Error("No se seleccionó una cuenta.");
    const address=accounts[0];
    const chain=await provider.request({method:"eth_chainId"});
    if(String(chain).toLowerCase()!=="0xaa36a7")throw new Error(EXPLAIN);
    if(g!==generation)throw new Error("La cuenta o red cambió; intenta nuevamente.");
    if(!bound&&typeof provider.on==="function"){provider.on("accountsChanged",()=>{invalidate("Cuenta cambiada. Vuelve a iniciar sesión.");});provider.on("chainChanged",()=>{invalidate("Red cambiada. Vuelve a iniciar sesión en Sepolia.");});bound=true;}
    $("wallet").textContent=address.slice(0,8)+"…"+address.slice(-6);
    say("Confirma en MetaMask la firma del mensaje SIWE de acceso.");
    const challenge=await call("/v1/siwe/challenge",{address});
    if(challenge.chain_id!==11155111 ||
       typeof challenge.message!=="string" ||
       !challenge.message.includes("\n"+address+"\n") ||
       !challenge.message.includes("\nChain ID: 11155111\n") ||
       !challenge.message.includes("Nonce: ") ||
       !/^Nonce: [a-f0-9]{32}$/m.test(challenge.message)){
      throw new Error("Red o contenido del desafío no coincide.");
    }
    const hex="0x"+Array.from(new TextEncoder().encode(challenge.message),b=>b.toString(16).padStart(2,"0")).join("");
    const signature=await provider.request({method:"personal_sign",params:[hex,address]});
    const current=await provider.request({method:"eth_accounts"});
    const currentChain=await provider.request({method:"eth_chainId"});
    if(g!==generation||String(current[0]).toLowerCase()!==address.toLowerCase()||String(currentChain).toLowerCase()!=="0xaa36a7")throw new Error("Cuenta o red cambiada; vuelve a iniciar sesión.");
    const verified=await call("/v1/siwe/verify",{nonce:challenge.nonce,signature});
    const session=await call("/v1/siwe/me",undefined,verified.access_token);
    if(g!==generation||!session.authenticated||session.address.toLowerCase()!==address.toLowerCase()){await call("/v1/siwe/logout",{},verified.access_token);throw new Error("Sesión no válida.");}
    token=verified.access_token;wallet=session.address;mark("session","Autenticada en Sepolia",true);
    $("connect").hidden=true;$("logout").hidden=false;say("Sesión activa por 15 minutos. No se realizó ninguna transacción.");
    const active=token;setTimeout(()=>{if(token===active)invalidate("Tu sesión expiró. Inicia sesión nuevamente.");},900000);
    try{
      await call("/v1/status",undefined,active);
      if(token===active){$("copy-personal").hidden=false;say("Sesión personal activa: puedes copiar el token API de solo lectura. Caduca al salir o en 15 minutos.");}
    }catch(e){if(token===active)say("Sesión SIWE activa. El acceso API personal está reservado a la dirección configurada.");}
  }catch(e){clear();say(e.message||"No se pudo iniciar sesión.");}
  finally{$("connect").disabled=false;}
}
$("connect").addEventListener("click",connect);
$("logout").addEventListener("click",()=>invalidate("Sesión cerrada."));
$("copy-personal").addEventListener("click",async()=>{
  if(!token||$("copy-personal").hidden)return;
  try{await navigator.clipboard.writeText(token);say("Token copiado. Úsalo como Authorization: Bearer; no lo compartas. Caduca en 15 minutos o al cerrar sesión.");}
  catch(e){say("No se pudo copiar; revisa los permisos del navegador.");}
});
$("refresh").addEventListener("click",load);
load();setInterval(load,60000);
