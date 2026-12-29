"use strict";
const $=id=>document.getElementById(id);
const CHAIN="0xaa36a7";
const specs={
 sky:{contract:"SKYTest",file:"/public/sky-artifact.json",import:"Importa SKY (18 decimales)."},
 genesis:{contract:"SkaycriptoGenesis",file:"/public/genesis-artifact.json",import:"Importa el NFT con el ID 1."}
};
const attempted=new Set();
let provider=null, account=null, busy=false, epoch=0, choosing=false;
const isAddress=a=>typeof a==="string"&&/^0x[0-9a-fA-F]{40}$/.test(a)&&!/^0x0{40}$/.test(a);
const status=(kind,msg)=>{$("status-"+kind).textContent=msg;};
function refresh(){
 $("check-wallet").disabled=busy||choosing;
 for(const kind of Object.keys(specs)) $("deploy-"+kind).disabled=busy||choosing||!account||attempted.has(kind);
}
function reset(msg){epoch++;account=null;$("recipient").textContent="Sin cuenta seleccionada";$("wallet-status").textContent=msg;refresh();}
function meta(){
 let p=window.ethereum;if(Array.isArray(p?.providers))p=p.providers.find(x=>x.isMetaMask);
 if(!p?.isMetaMask||typeof p.request!=="function")throw Error("Abre esta página en MetaMask.");
 return p;
}
async function choose(){
 if(busy||choosing)return;
 choosing=true;refresh();
 try{
   const p=meta();
   if(provider!==p&&typeof p.on==="function"){
     p.on("accountsChanged",()=>reset("Cambió la cuenta. Selecciona de nuevo."));
     p.on("chainChanged",()=>reset("Cambió la red. Selecciona Sepolia y vuelve a conectar."));
     p.on("disconnect",()=>reset("Wallet desconectada."));
   }
   provider=p;
   await p.request({method:"eth_requestAccounts"});
   const g=epoch, a=await p.request({method:"eth_accounts"}), chain=await p.request({method:"eth_chainId"});
   if(g!==epoch||String(chain).toLowerCase()!==CHAIN||!isAddress(a?.[0]))throw Error("Selecciona una cuenta de prueba y la red Sepolia.");
   account=a[0];$("recipient").textContent=account;$("wallet-status").textContent="Cuenta seleccionada. Cada creación exige tu confirmación en MetaMask.";
 }catch(e){reset(e?.code===4001?"Conexión cancelada.":"No se pudo conectar. Comprueba que MetaMask está en Sepolia.");}
 finally{choosing=false;refresh();}
}
async function deploy(kind){
 if(busy||choosing||!account||!provider||!specs[kind]||attempted.has(kind))return;
 const p=provider,g=epoch,recipient=account,spec=specs[kind];busy=true;refresh();let requested=false;
 try{
   const res=await fetch(spec.file,{credentials:"omit",cache:"no-store"});
   if(!res.ok)throw Error("Artefacto no disponible.");
   const a=await res.json();
   if(a.chainId!==11155111||a.contractName!==spec.contract||!/^0x(?:[a-f0-9]{2})+$/i.test(a.bytecode))throw Error("Artefacto inválido.");
   const data=a.bytecode+recipient.slice(2).padStart(64,"0");
   const current=await p.request({method:"eth_accounts"}),chain=await p.request({method:"eth_chainId"});
   if(g!==epoch||current?.[0]?.toLowerCase()!==recipient.toLowerCase()||String(chain).toLowerCase()!==CHAIN)throw Error("Cambió la cuenta o red. Conecta de nuevo.");
   status(kind,"Revisa MetaMask: Sepolia, creación de contrato, valor 0 y solo gas de prueba. Confirma si estás de acuerdo.");
   attempted.add(kind);requested=true;
   const tx=await p.request({method:"eth_sendTransaction",params:[{from:recipient,data,value:"0x0",chainId:CHAIN}]});
   if(!/^0x[0-9a-f]{64}$/i.test(tx))throw Error("Hash inválido.");
   const link=$("tx-"+kind);link.href="https://sepolia.etherscan.io/tx/"+tx;link.hidden=false;
   status(kind,"Enviada; esperando recibo de Sepolia.");
   for(let i=0;i<30;i++){
     if(String(await p.request({method:"eth_chainId"})).toLowerCase()!==CHAIN)throw Error("Red modificada.");
     const r=await p.request({method:"eth_getTransactionReceipt",params:[tx]});
     if(r){
       if(r.status!=="0x1"||!isAddress(r.contractAddress)||!r.transactionHash||r.transactionHash.toLowerCase()!==tx.toLowerCase()){
         status(kind,"El recibo no confirma la creación. Revisa el explorador.");return;
       }
       const node=$("address-"+kind);node.textContent="Contrato: "+r.contractAddress+" · "+spec.import;node.hidden=false;
       status(kind,"Confirmado en Sepolia.");return;
     }
     await new Promise(resolve=>setTimeout(resolve,4000));
   }
   status(kind,"Pendiente. Revisa la transacción en el explorador antes de volver a intentar.");
 }catch(e){
   if(requested&&e?.code===4001){attempted.delete(kind);status(kind,"Cancelaste la operación en MetaMask.");}
   else if(requested)status(kind,"Resultado no verificado. Revisa el historial en MetaMask antes de repetir.");
   else status(kind,e instanceof Error?e.message:"No se pudo preparar la transacción.");
 }finally{busy=false;refresh();}
}
$("check-wallet").addEventListener("click",choose);
$("deploy-sky").addEventListener("click",()=>deploy("sky"));
$("deploy-genesis").addEventListener("click",()=>deploy("genesis"));
