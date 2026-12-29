"use strict";
const el=id=>document.getElementById(id);
const set=(id,text)=>{el(id).textContent=String(text);};
async function call(path,opt={}){
  const key=el("key").value;
  if(!key)throw new Error("Introduce una clave API de pruebas.");
  const r=await fetch(path,{...opt,headers:{"X-API-Key":key,...(opt.headers||{})},cache:"no-store",credentials:"omit"});
  if(!r.ok)throw new Error("API: HTTP "+r.status);
  return r.json();
}
function bind(id,output,fn){el(id).addEventListener("click",async()=>{set(output,"Consultando…");try{await fn()}catch(e){set(output,e.message||"Consulta no disponible.");}});}
bind("check","status",async()=>{
  const d=await call("/v1/status");
  set("status","API "+d.version+" · Red configurada "+d.chain_id+"\nModo: "+d.mode+" · RPC: "+(d.rpc_configured?"configurado":"no configurado"));
});
el("clear").addEventListener("click",()=>{el("key").value="";for(const id of ["status","balanceResult","networkResult","verifyResult","walletResult"])set(id,"Sin consultar.");});
bind("wallet","walletResult",async()=>{
  if(!window.ethereum || typeof window.ethereum.request!=="function")throw new Error("No se detectó un proveedor de wallet. Abre el panel en MetaMask o en un navegador con su extensión.");
  const accounts=await window.ethereum.request({method:"eth_requestAccounts"});
  const chain=await window.ethereum.request({method:"eth_chainId"});
  if(!Array.isArray(accounts)||!accounts.length)throw new Error("No hay cuenta pública seleccionada.");
  let result="Dirección seleccionada: "+accounts[0]+"\nRed: "+chain+(String(chain).toLowerCase()==="0xaa36a7"?" (Sepolia)":" (no es Sepolia)");
  try{
    const d=await call("/v1/wallet");
    result+="\nComparación con seguimiento: "+(d.address.toLowerCase()===accounts[0].toLowerCase()?"coincide":"no coincide");
  }catch(e){result+="\nNo se pudo consultar la dirección registrada: "+e.message;}
  set("walletResult",result);
});
bind("network","networkResult",async()=>{
  const d=await call("/v1/sepolia/status");
  set("networkResult","Sepolia confirmada · Chain ID "+d.chain_id+"\nBloque "+d.block_number);
});
bind("balance","balanceResult",async()=>{
  const d=await call("/v1/wallet");
  set("balanceResult",d.address+"\nRed "+d.chain_id+" · Saldo en wei de prueba: "+d.balance_wei+"\nNonce/transacciones: "+d.transaction_count);
});
bind("verify","verifyResult",async()=>{
  const file=el("fixture").files[0];if(!file||file.size>20000)throw new Error("Selecciona un archivo de prueba JSON menor de 20 KB.");
  const obj=JSON.parse(await file.text());
  const d=await call("/v1/verify",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(obj)});
  set("verifyResult",(d.valid?"Firmas válidas":"Verificación rechazada")+" · "+d.reason);
});
