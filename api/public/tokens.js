"use strict";
const $=id=>document.getElementById(id);
const chainId="0xaa36a7";
let provider=null, account=null, busy=false, epoch=0;
const assets={sky:{name:"SKYTest",label:"SKY",artifact:"/public/sky-artifact.json"},genesis:{name:"SkaycriptoGenesis",label:"Génesis #001",artifact:"/public/genesis-artifact.json"}};
const attempted=new Set();
const buttons=()=>{for(const k of Object.keys(assets))$("deploy-"+k).disabled=busy||!account||attempted.has(k)};
const say=msg=>{$("deploy-msg").textContent=msg};
const reset=()=>{epoch++;account=null;$("recipient").textContent="Sin seleccionar";buttons()};
function address(a){return typeof a==="string" && /^0x[0-9a-fA-F]{40}$/.test(a) && !/^0x0{40}$/.test(a)}
function metamask(){
  let p=window.ethereum;
  if(Array.isArray(p?.providers))p=p.providers.find(x=>x.isMetaMask);
  if(!p?.isMetaMask||typeof p.request!=="function")throw new Error("Abre la página en el navegador de MetaMask.");
  return p;
}
async function choose(){
  if(busy)return;
  try{
    const p=metamask();
    if(provider!==p && typeof p.on==="function"){
      p.on("accountsChanged",()=>{reset();say("La cuenta cambió. Selecciona de nuevo.");});
      p.on("chainChanged",()=>{reset();say("La red cambió. Selecciona Sepolia y vuelve a conectar.");});
    }
    provider=p;const a=await p.request({method:"eth_requestAccounts"});
    if(String(await p.request({method:"eth_chainId"})).toLowerCase()!==chainId)throw new Error("Selecciona la red de pruebas Sepolia en MetaMask.");
    if(!address(a?.[0]))throw new Error("No hay cuenta seleccionada.");
    account=a[0];$("recipient").textContent=account;buttons();say("Verifica la dirección receptora. Crear el contrato requiere confirmación de MetaMask y gas de prueba.");
  }catch(e){reset();say(e.message||"No se pudo conectar.")}
}
async function deploy(kind){
  if(busy||!account||!provider||!assets[kind]||attempted.has(kind))return;
  const asset=assets[kind];
  const recipient=account,g=epoch,p=provider;busy=true;buttons();$("check-wallet").disabled=true;
  $("tx-link").hidden=true;$("contract-info").hidden=true;
  let requested=false;
  try{
    const json=await fetch(asset.artifact,{cache:"no-store",credentials:"omit"});
    if(!json.ok)throw new Error("No se pudo cargar el contrato compilado.");
    const artifact=await json.json();
    if(artifact.chainId!==11155111 || artifact.contractName!==asset.name || !/^0x(?:[a-fA-F0-9]{2})+$/.test(artifact.bytecode))throw new Error("Artefacto inválido.");
    const data=artifact.bytecode + recipient.slice(2).padStart(64,"0");
    const current=await p.request({method:"eth_accounts"});
    const network=await p.request({method:"eth_chainId"});
    if(g!==epoch || current?.[0]?.toLowerCase()!==recipient.toLowerCase() || String(network).toLowerCase()!==chainId)throw new Error("Cambió la cuenta o la red; cancela y vuelve a conectar.");
    say("Comprueba que MetaMask muestra Sepolia, creación de contrato, valor 0 y solo gas de prueba. Confirma únicamente si estás de acuerdo.");
    attempted.add(kind);requested=true;
    const hash=await p.request({method:"eth_sendTransaction",params:[{from:recipient,data,value:"0x0",chainId}]});
    if(!/^0x[0-9a-fA-F]{64}$/.test(hash))throw new Error("Identificador de transacción inválido.");
    const a=$("tx-link");a.href="https://sepolia.etherscan.io/tx/"+hash;a.hidden=false;
    say("Transacción enviada. Esperando confirmación de Sepolia…");
    for(let i=0;i<30;i++){
      if(String(await p.request({method:"eth_chainId"})).toLowerCase()!==chainId)throw new Error("Red cambiada. Revisa el enlace de la transacción en Sepolia.");
      const r=await p.request({method:"eth_getTransactionReceipt",params:[hash]});
      if(r){
        if(r.status!=="0x1"||!address(r.contractAddress))throw new Error("El despliegue no se confirmó correctamente; revisa el explorador.");
        $("contract-label").textContent="Contrato "+asset.label;$("contract-address").textContent=r.contractAddress;$("contract-info").hidden=false;
        say(kind==="sky"?"Confirmado en Sepolia. Importa el token SKY (18 decimales).":"Confirmado en Sepolia. Importa el NFT mediante su dirección de contrato e ID 1 en una cartera compatible.");return;
      }
      await new Promise(resolve=>setTimeout(resolve,4000));
    }
    say("La transacción sigue pendiente. Revisa el explorador antes de intentar otro despliegue.");
  }catch(e){if(requested && e.code===4001)attempted.delete(kind);say(requested && e.code!==4001?"No se pudo verificar el resultado. Revisa tu historial en MetaMask antes de repetir.":(e.message||"No se pudo desplegar."))}
  finally{busy=false;$("check-wallet").disabled=false;buttons();}
}
$("check-wallet").addEventListener("click",choose);
$("deploy-sky").addEventListener("click",()=>deploy("sky"));
$("deploy-genesis").addEventListener("click",()=>deploy("genesis"));
