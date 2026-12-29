"use strict";
const $=id=>document.getElementById(id);
const chainId="0xaa36a7";
let provider=null, account=null, busy=false, epoch=0;
const say=msg=>{$("deploy-msg").textContent=msg};
const reset=()=>{epoch++;account=null;$("recipient").textContent="Sin seleccionar";$("deploy-sky").disabled=true};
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
    account=a[0];$("recipient").textContent=account;$("deploy-sky").disabled=false;say("Verifica la dirección receptora. Crear el contrato requiere confirmación de MetaMask y gas de prueba.");
  }catch(e){reset();say(e.message||"No se pudo conectar.")}
}
async function deploy(){
  if(busy||!account||!provider)return;
  const recipient=account,g=epoch,p=provider;busy=true;$("deploy-sky").disabled=true;$("check-wallet").disabled=true;
  $("tx-link").hidden=true;$("contract-info").hidden=true;
  let sent=false;
  try{
    const json=await fetch("/public/sky-artifact.json",{cache:"no-store",credentials:"omit"});
    if(!json.ok)throw new Error("No se pudo cargar el contrato compilado.");
    const artifact=await json.json();
    if(artifact.chainId!==11155111 || artifact.contractName!=="SKYTest" || !/^0x(?:[a-fA-F0-9]{2})+$/.test(artifact.bytecode))throw new Error("Artefacto inválido.");
    const data=artifact.bytecode + recipient.slice(2).padStart(64,"0");
    const current=await p.request({method:"eth_accounts"});
    const network=await p.request({method:"eth_chainId"});
    if(g!==epoch || current?.[0]?.toLowerCase()!==recipient.toLowerCase() || String(network).toLowerCase()!==chainId)throw new Error("Cambió la cuenta o la red; cancela y vuelve a conectar.");
    say("Comprueba que MetaMask muestra Sepolia, creación de contrato, valor 0 y solo gas de prueba. Confirma únicamente si estás de acuerdo.");
    const hash=await p.request({method:"eth_sendTransaction",params:[{from:recipient,data,value:"0x0",chainId}]});
    if(!/^0x[0-9a-fA-F]{64}$/.test(hash))throw new Error("Identificador de transacción inválido.");
    sent=true;const a=$("tx-link");a.href="https://sepolia.etherscan.io/tx/"+hash;a.hidden=false;
    say("Transacción enviada. Esperando confirmación de Sepolia…");
    for(let i=0;i<30;i++){
      if(String(await p.request({method:"eth_chainId"})).toLowerCase()!==chainId)throw new Error("Red cambiada. Revisa el enlace de la transacción en Sepolia.");
      const r=await p.request({method:"eth_getTransactionReceipt",params:[hash]});
      if(r){
        if(r.status!=="0x1"||!address(r.contractAddress))throw new Error("El despliegue no se confirmó correctamente; revisa el explorador.");
        $("contract-address").textContent=r.contractAddress;$("contract-info").hidden=false;
        say("Confirmado en Sepolia. Importa el contrato en MetaMask como token personalizado SKY (18 decimales).");return;
      }
      await new Promise(resolve=>setTimeout(resolve,4000));
    }
    say("La transacción sigue pendiente. Revisa el explorador antes de intentar otro despliegue.");
  }catch(e){say(e.message||"No se pudo desplegar.")}
  finally{busy=false;$("check-wallet").disabled=false;$("deploy-sky").disabled=sent||!account||g!==epoch;}
}
$("check-wallet").addEventListener("click",choose);
$("deploy-sky").addEventListener("click",deploy);
