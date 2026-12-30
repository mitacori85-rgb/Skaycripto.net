"use strict";
const el=id=>document.getElementById(id), put=(id,value)=>{el(id).textContent=value;};
let token=null,generation=0,provider=null,bound=false,active="",collections=[],watched=new Set();
const chain="0xaa36a7", queryVersions=new Map();
async function call(path,body,access,expectedStatus){const headers={};const controller=new AbortController(), timer=setTimeout(()=>controller.abort(),25000);const opts={headers,cache:"no-store",credentials:"omit",signal:controller.signal};if(body!==undefined){opts.method="POST";headers["Content-Type"]="application/json";opts.body=JSON.stringify(body);}if(access)headers.Authorization="Bearer "+access;try{const r=await fetch(path,opts);if(expectedStatus!==undefined?r.status!==expectedStatus:!r.ok){if(r.status===429&&path.startsWith("/beta/web3/etherscan/"))throw new Error("Cuota de Etherscan agotada. Espera el límite indicado o consulta el Explorador Sepolia.");throw new Error("Solicitud rechazada (HTTP "+r.status+").");}return r.status===204?null:await r.json();}finally{clearTimeout(timer);}}
async function loadStatus(){try{const h=await call("/health");put("api-status",h.status==="ok"?"En línea":"No disponible");}catch{put("api-status","No disponible");}try{const n=await call("/sepolia/status");if(n.chain_id!==11155111||n.connected!==true||!Number.isSafeInteger(n.block_number)||n.block_number<=0||!Number.isSafeInteger(n.checked_at)||n.checked_at<=0)throw Error();put("network-status","Conectada");put("block",Number(n.block_number).toLocaleString("es-MX"));put("checked","Verificado "+new Date(n.checked_at*1000).toLocaleTimeString("es-MX"));}catch{put("network-status","Sin verificar");put("block","—");put("checked","No se pudo verificar");}}
async function clear(message){generation++;const old=token;token=null;bountySession();put("session","Sin sesión");put("wallet-address","Sin billetera conectada");el("connect").hidden=false;el("logout").hidden=true;el("copy-personal").hidden=true;el("wallet-balance").hidden=true;el("token-balance").disabled=true;el("mcp-query").disabled=true;el("x402-run").disabled=true;put("x402-result","Inicia sesión en MetaMask.");put("mcp-result","Inicia sesión con MetaMask.");put("balance-result","");put("token-result","Inicia sesión con MetaMask.");put("wallet-message",message);if(old){try{await call("/auth/logout",{},old);}catch{}}}
async function connect(){const id=++generation;let issued=null;el("connect").disabled=true;try{provider=window.ethereum;if(Array.isArray(provider?.providers))provider=provider.providers.find(p=>p.isMetaMask);if(!provider?.isMetaMask||typeof provider.request!=="function")throw Error("Abre esta página en el navegador de MetaMask o activa su extensión.");const a=(await provider.request({method:"eth_requestAccounts"}))[0];if(!/^0x[0-9a-fA-F]{40}$/.test(a||""))throw Error("No hay una cuenta seleccionada.");if(String(await provider.request({method:"eth_chainId"})).toLowerCase()!==chain)throw Error("Selecciona Ethereum Sepolia en MetaMask.");if(!bound&&provider.on){provider.on("accountsChanged",()=>clear("Cuenta cambiada. Vuelve a iniciar sesión."));provider.on("chainChanged",()=>clear("Red cambiada. Vuelve a iniciar sesión."));bound=true;}const c=await call("/auth/nonce",{address:a});if(id!==generation||typeof c.message!=="string"||!/^[0-9a-f]{32}$/.test(c.nonce||"")||c.message.split("\n")[0]!==location.origin+" wants you to sign in with your Ethereum account:"||c.message.split("\n")[1]?.toLowerCase()!==a.toLowerCase()||!c.message.includes("URI: "+location.origin+"\nVersion: 1\nChain ID: 11155111\nNonce: "+c.nonce+"\n"))throw Error("El desafío no coincide con el origen o la red.");put("wallet-message","Confirma la firma de acceso en MetaMask. No es una transacción.");const hex="0x"+Array.from(new TextEncoder().encode(c.message),b=>b.toString(16).padStart(2,"0")).join("");const signature=await provider.request({method:"personal_sign",params:[hex,a]});if(id!==generation||String((await provider.request({method:"eth_accounts"}))[0]).toLowerCase()!==a.toLowerCase()||String(await provider.request({method:"eth_chainId"})).toLowerCase()!==chain)throw Error("La cuenta o red cambió.");const v=await call("/auth/verify",{nonce:c.nonce,message:c.message,signature});issued=v.access_token;const me=await call("/auth/me",undefined,issued);if(id!==generation||me.address.toLowerCase()!==a.toLowerCase())throw Error("Sesión no válida.");token=issued;issued=null;bountySession();put("session","Autenticada");put("wallet-address",me.address);el("connect").hidden=true;el("logout").hidden=false;el("wallet-balance").hidden=false;el("token-balance").disabled=false;el("mcp-query").disabled=false;el("x402-run").disabled=false;put("x402-result","Listo para una firma sin pagos.");put("wallet-message","Sesión de prueba activa durante 15 minutos.");const current=token;setTimeout(()=>{if(token===current)clear("Sesión expirada.");},900000);try{const personal=await call("/v1/personal/status",undefined,current);if(token===current&&personal.authenticated&&personal.read_only){el("copy-personal").hidden=false;put("wallet-message","Acceso personal activo. Puedes copiar tu token API de solo lectura; expira al cerrar sesión o en 15 minutos.");}}catch{/* Other wallets keep ordinary SIWE sessions. */}}catch(e){if(issued){try{await call("/auth/logout",{},issued);}catch{}} await clear(e.message||"No se pudo autenticar.");}finally{el("connect").disabled=false;}}
function render(){const c=collections.find(x=>x.id===active);el("tabs").replaceChildren();for(const x of collections){const b=document.createElement("button");b.textContent=x.label;b.setAttribute("aria-pressed",String(x.id===active));b.addEventListener("click",()=>{active=x.id;render();});el("tabs").append(b);}el("assets").replaceChildren();for(const x of c?.assets||[]){const tr=document.createElement("tr"),a=document.createElement("td"),name=document.createElement("strong"),sub=document.createElement("small");name.textContent=x.symbol;sub.textContent=x.name;a.append(name,sub);const p=document.createElement("td");p.textContent=Number(x.price).toLocaleString("es-MX",{maximumFractionDigits:2});const d=document.createElement("td");d.textContent=(x.change>0?"+":"")+x.change+"%";d.className=x.change>=0?"up":"down";const t=document.createElement("td"),b=document.createElement("button");b.className="watch";b.textContent=watched.has(x.symbol)?"Guardado":"Guardar";b.setAttribute("aria-pressed",String(watched.has(x.symbol)));b.addEventListener("click",()=>{watched.has(x.symbol)?watched.delete(x.symbol):watched.add(x.symbol);render();});t.append(b);tr.append(a,p,d,t);el("assets").append(tr);}put("watch-count",watched.size+" activos guardados en esta visita.");}
async function loadCollections(){try{const d=await call("/beta/collections");if(d.mode!=="simulation"||d.market_data!==false)throw Error();collections=d.collections;active=collections[0].id;render();}catch{put("watch-count","Colecciones no disponibles.");}}
async function runShield(){el("run-shield").disabled=true;put("shield-result","Verificando firmas locales…");try{const d=await call("/beta/shield");if(!d.valid||!d.tamper_rejected||!d.replay_rejected||d.broadcast||d.real_funds)throw Error();put("shield-result","Prueba superada: firmas válidas, alteración rechazada y repetición rechazada. Sin transacciones.");}catch{put("shield-result","No se pudo verificar la prueba criptográfica.");}finally{el("run-shield").disabled=false;}}
el("copy-personal").addEventListener("click",async()=>{if(!token||el("copy-personal").hidden)return;try{await navigator.clipboard.writeText(token);put("wallet-message","Token copiado. Usa Authorization: Bearer. No lo compartas.");}catch{put("wallet-message","No se pudo copiar. Revisa los permisos del navegador.");}});
el("connect").addEventListener("click",connect);el("logout").addEventListener("click",()=>clear("Sesión cerrada."));el("run-shield").addEventListener("click",runShield);loadStatus();loadCollections();setInterval(loadStatus,60000);
const addressPattern=/^0x[0-9a-fA-F]{40}$/, hashPattern=/^0x[0-9a-fA-F]{64}$/;
async function query(id,output,fn,requiresAuth=false){
  const b=el(id), previous=token, version=(queryVersions.get(output)||0)+1;
  queryVersions.set(output,version);
  const current=()=>queryVersions.get(output)===version&&(!requiresAuth||token===previous);
  b.disabled=true;put(output,"Consultando…");
  try{
    const data=await fn();
    if(current())put(output,JSON.stringify(data,null,2));
  }catch(e){if(current())put(output,e.message||"Consulta no disponible.");}
  finally{b.disabled=requiresAuth&&!token;}
}
function addressInput(id){const a=el(id).value.trim();if(!addressPattern.test(a))throw Error("Dirección Ethereum inválida.");return a;}
el("find-block").addEventListener("click",()=>query("find-block","explorer-result",()=>{
  const n=el("block-query").value.trim();if(!/^(latest|0|[1-9][0-9]{0,15})$/.test(n))throw Error("Número de bloque inválido.");
  return call("/beta/web3/blocks/"+n);
}));
el("find-tx").addEventListener("click",()=>query("find-tx","explorer-result",()=>{
  const h=el("tx-query").value.trim();if(!hashPattern.test(h))throw Error("Hash inválido.");
  return call("/beta/web3/transactions/"+h);
}));
el("find-contract").addEventListener("click",()=>query("find-contract","explorer-result",()=>call("/beta/web3/contracts/"+addressInput("contract-query"))));
el("wallet-balance").addEventListener("click",()=>query("wallet-balance","balance-result",async()=>{
  if(!token)throw Error("Inicia sesión primero.");
  const d=await call("/beta/web3/wallet",undefined,token);
  const wei=BigInt(d.balance_wei),unit=10n**18n;
  return {direccion:d.address, saldo_ETH_Sepolia:(wei/unit).toString()+"."+(wei%unit).toString().padStart(18,"0"), saldo_wei:d.balance_wei, nonce:d.transaction_count, red:"Sepolia · solo lectura"};
},true));
el("token-standard").addEventListener("change",()=>{el("token-id-row").hidden=el("token-standard").value!=="erc1155";});
el("token-balance").addEventListener("click",()=>query("token-balance","token-result",()=>{
  if(!token)throw Error("Inicia sesión primero.");
  const a=addressInput("token-contract"),standard=el("token-standard").value,params=new URLSearchParams({standard});
  if(standard==="erc1155"){const i=el("token-id").value.trim();if(!/^(0|[1-9][0-9]{0,77})$/.test(i)||BigInt(i)>=2n**256n)throw Error("Token ID inválido.");params.set("token_id",i);}
  return call("/beta/web3/tokens/"+a+"?"+params,undefined,token);
},true));

el("find-address").addEventListener("click",()=>query("find-address","explorer-result",()=>call("/beta/web3/addresses/"+addressInput("address-query"))));
el("find-gas").addEventListener("click",()=>query("find-gas","explorer-result",()=>call("/beta/web3/gas")));

const mcpBase="/beta/web3/etherscan/";
el("mcp-check").addEventListener("click",async()=>{
  el("mcp-check").disabled=true;put("mcp-status","Comprobando Etherscan…");
  try{const d=await call(mcpBase+"status");
    if(d.state==="rate_limited"&&d.connected===false){
      const minutes=Math.max(1,Math.ceil(d.retry_after_seconds/60));
      put("mcp-status","Cuota de Etherscan agotada. Pausa preventiva: "+minutes+" min. Consulta el Explorador Sepolia, independiente de Etherscan.");
      return;
    }
    if(!d.connected||!d.sepolia_supported||!d.live_balance_probe||d.chain_id!==11155111)throw Error();
    put("mcp-status","Conectado · "+d.mode+" · Sepolia");
  }catch{put("mcp-status","Etherscan no disponible o límite alcanzado.");}
  finally{el("mcp-check").disabled=false;}
});
el("mcp-query").addEventListener("click",()=>query("mcp-query","mcp-result",()=>{
  if(!token)throw Error("Inicia sesión primero.");
  const kind=el("mcp-kind").value,v=el("mcp-value").value.trim();
  if(kind==="tx-status"){
    if(!hashPattern.test(v))throw Error("Hash de transacción inválido.");
    return call(mcpBase+"transactions/status/"+v,undefined,token);
  }
  if(!addressPattern.test(v))throw Error("Dirección pública inválida.");
  const routes={balance:"balance/"+v,transactions:"transactions/"+v,transfers:"transfers/"+v,
    source:"contracts/"+v+"/source",abi:"contracts/"+v+"/abi"};
  if(!Object.hasOwn(routes,kind))throw Error("Consulta inválida.");
  return call(mcpBase+routes[kind],undefined,token);
},true));

el("sochain-check").addEventListener("click",()=>query("sochain-check","sochain-result",()=>call("/beta/sochain/"+el("sochain-mode").value+"/network/"+el("sochain-net").value)));


// The typed data is reconstructed locally: a server response cannot choose a
// token contract, transfer type, spender, amount or different chain to sign.
el("x402-run").addEventListener("click",async()=>{
  const session=token, id=generation, b=el("x402-run");
  if(!session||!provider)return;
  b.disabled=true;
  const current=()=>session===token&&id===generation;
  const context=async a=>current()&&String((await provider.request({method:"eth_accounts"}))[0]).toLowerCase()===a.toLowerCase()&&String(await provider.request({method:"eth_chainId"})).toLowerCase()===chain&&current();
  try{
    const me=await call("/auth/me",undefined,session),a=me.address;
    if(!addressPattern.test(a)||!await context(a))throw Error("Cuenta o red incorrecta.");
    const d=await call("/beta/x402/challenge",{},session,402);
    const now=Math.floor(Date.now()/1000);
    if(d.mode!=="simulation"||d.real_funds!==false||d.broadcast_enabled!==false||d.settlement_enabled!==false||d.chain_id!==11155111||d.demo_units!=="1000000"||!hashPattern.test(d.nonce)||!Number.isSafeInteger(d.issued_at)||!Number.isSafeInteger(d.expires_at)||d.expires_at-d.issued_at!==120||d.issued_at>now+30||d.expires_at<=now||!await context(a))throw Error("Desafío inválido.");
    const typed={
      types:{EIP712Domain:[{name:"name",type:"string"},{name:"version",type:"string"},{name:"chainId",type:"uint256"}],
        SkaycriptoSimulation:[{name:"payer",type:"address"},{name:"origin",type:"string"},{name:"resource",type:"string"},{name:"demoUnits",type:"uint256"},{name:"nonce",type:"bytes32"},{name:"validAfter",type:"uint256"},{name:"validBefore",type:"uint256"}]},
      primaryType:"SkaycriptoSimulation",domain:{name:"Skaycripto simulation - NO PAYMENT",version:"1",chainId:11155111},
      message:{payer:a,origin:location.origin,resource:"/beta/x402/demo",demoUnits:"1000000",nonce:d.nonce,validAfter:d.issued_at,validBefore:d.expires_at}
    };
    put("x402-result","Revisa en MetaMask la firma de simulación. No confirmes ninguna transacción.");
    const signature=await provider.request({method:"eth_signTypedData_v4",params:[a,JSON.stringify(typed)]});
    if(!await context(a))throw Error("Cuenta o red cambió.");
    const v=await call("/beta/x402/verify",{nonce:d.nonce,signature},session);
    if(!v.verified||v.settled!==false||v.paid!==false||v.real_funds!==false||v.transaction_hash!==null)throw Error("Resultado de simulación inválido.");
    if(current())put("x402-result","Firma verificada. Simulación completada sin cobrar ni mover fondos.");
  }catch(e){if(current())put("x402-result",e.message||"Firma no completada.");}
  finally{b.disabled=!token;}
});


let bountyMode=null;
function bountySession(){const active=!!token&&!!bountyMode;el("bounty-send").disabled=!active;el("bounty-list").disabled=!active;el("bounty-title").disabled=!active||bountyMode!=="private";el("bounty-details").disabled=!active||bountyMode!=="private";if(!token){put("bounty-result","Inicia sesión con MetaMask.");el("bounty-title").value="Reporte sintético de prueba";el("bounty-details").value="Ejemplo ficticio; no describe una vulnerabilidad real.";}}
async function bountyStatus(){try{const s=await call("/beta/bounty/status");bountyMode=s.mode==="private"&&s.persistent?"private":s.mode==="demo"?"demo":null;put("bounty-status",bountyMode==="private"?"Recepción privada habilitada.":bountyMode==="demo"?"Solo reportes sintéticos. Se eliminan al reiniciar el servidor. No envíes vulnerabilidades reales.":"Recepción no disponible.");}catch{bountyMode=null;put("bounty-status","Recepción no disponible.");}bountySession();}
async function bountyCall(send){const current=token;if(!current||!bountyMode)return;const button=el(send?"bounty-send":"bounty-list");button.disabled=true;try{const data=send?{component:el("bounty-component").value,severity:el("bounty-severity").value,title:el("bounty-title").value,details:el("bounty-details").value}:undefined;const r=await call("/beta/bounty/reports",data,current);if(token===current){put("bounty-result",JSON.stringify(r,null,2));if(send&&bountyMode==="private"){el("bounty-title").value="";el("bounty-details").value="";}}}catch(e){if(token===current)put("bounty-result",e.message);}finally{bountySession();}}
el("bounty-send").addEventListener("click",()=>bountyCall(true));el("bounty-list").addEventListener("click",()=>bountyCall(false));bountyStatus();
