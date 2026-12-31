'use strict';
const $=id=>document.getElementById(id);
$('menu').addEventListener('click',()=>{const open=$('navigation').classList.toggle('open');$('menu').setAttribute('aria-expanded',String(open))});
document.querySelectorAll('#navigation a').forEach(a=>a.addEventListener('click',()=>{$('navigation').classList.remove('open');$('menu').setAttribute('aria-expanded','false')}));
function badge(el,text,tone=''){el.textContent=text;el.className='status '+tone}
async function read(path){
 const ctrl=new AbortController(), timeout=setTimeout(()=>ctrl.abort(),12000);
 try {const r=await fetch('/api/'+path,{signal:ctrl.signal,cache:'no-store',credentials:'omit',headers:{Accept:'application/json'}});if(!r.ok)throw Error('HTTP '+r.status);return await r.json();}finally{clearTimeout(timeout)}
}
function action(buttonId,badgeId,resultId,run){$(buttonId).addEventListener('click',async()=>{const b=$(buttonId);b.disabled=true;badge($(badgeId),'Consultando');$(resultId).textContent='Consultando staging…';try{await run();}catch(e){badge($(badgeId),'No verificado','warn');$(resultId).textContent='No se pudo validar la respuesta de Railway. Consulta la fuente original.';}finally{b.disabled=false}})}
action('checkApi','apiBadge','apiResult',async()=>{const h=await read('health');$('apiVersion').textContent=typeof h.version==='string'?h.version:'Versión no informada';$('blockResult').textContent='—';$('networkResult').textContent='Pendiente';if(h.status!=='ok'||h.mode!=='test-only')throw Error('Estado inesperado');badge($('apiBadge'),'API en línea','ok');try{const n=await read('network');if(n.connected!==true||n.chain_id!==11155111||n.read_only!==true||!Number.isInteger(n.block_number)||n.block_number<=0)throw Error('Red no verificada');$('networkResult').textContent='Sepolia conectada';$('blockResult').textContent=n.block_number.toLocaleString('es-MX');$('apiResult').textContent='API y Sepolia confirmadas · consulta de solo lectura.';}catch(e){$('networkResult').textContent='No verificada';$('apiResult').textContent='API en línea; no se pudo confirmar Sepolia.';}});
action('checkShield','shieldBadge','shieldResult',async()=>{const d=await read('shield');if(d.mode!=='experimental-off-chain'||d.valid!==true||d.tamper_rejected!==true||d.replay_rejected!==true||d.broadcast!==false||d.real_funds!==false)throw Error('Prueba no confirmada');badge($('shieldBadge'),'Prueba superada','ok');$('shieldResult').textContent='Firma válida; manipulación y repetición rechazadas. Sin difusión ni fondos reales.';});
action('checkScan','scanBadge','scanResult',async()=>{const d=await read('block');const n=d.number??d.block_number;if(d.chain_id!==11155111||d.read_only!==true||!Number.isInteger(n)||n<=0)throw Error('Bloque inválido');badge($('scanBadge'),'Consulta válida','ok');$('scanResult').textContent='Bloque Sepolia '+n.toLocaleString('es-MX')+(typeof d.block_hash==='string'?' · '+d.block_hash:'');});
let connected=false;
async function updateWallet(accounts){
 $('walletBalance').textContent='—';let address=accounts&&accounts[0];let chain=await window.ethereum.request({method:'eth_chainId'});let network=parseInt(chain,16);
 $('walletAddress').textContent=address?address.slice(0,10)+'…'+address.slice(-6):'—';$('walletAddress').title=address||'';$('walletChain').textContent=Number.isFinite(network)?String(network):'—';
 if(!address){connected=false;badge($('walletBadge'),'Desconectada');$('walletResult').textContent='No hay una cuenta conectada.';$('connectWallet').textContent='Conectar MetaMask';return;}
 connected=true;
 if(network===11155111){
  const label='Sepolia';
  badge($('walletBadge'),label,'ok');$('walletResult').textContent='Cuenta conectada a '+label+'. Consulta de solo lectura; no se ha firmado ni enviado ninguna transacción.';
  try{const raw=await window.ethereum.request({method:'eth_getBalance',params:[address,'latest']});const wei=BigInt(raw);const whole=wei/1000000000000000000n;const frac=(wei%1000000000000000000n).toString().padStart(18,'0').slice(0,8);$('walletBalance').textContent=whole+'.'+frac+' ETH'+(network===11155111?' (test)':'');}
  catch(e){$('walletBalance').textContent='No disponible';}
 }else{badge($('walletBadge'),'Otra red','warn');$('walletResult').textContent='Cambia manualmente a Sepolia para poder consultar el saldo.';}
 $('connectWallet').textContent='Actualizar conexión';
}
$('connectWallet').addEventListener('click',async()=>{
 const provider=window.ethereum;
 if(!provider||typeof provider.request!=='function'){badge($('walletBadge'),'No detectada','warn');$('walletResult').textContent='No se detectó una billetera Web3. Abre este sitio en MetaMask o en un navegador compatible.';return;}
 $('connectWallet').disabled=true;
 try{await updateWallet(await provider.request({method:connected?'eth_accounts':'eth_requestAccounts'}));}
 catch(e){badge($('walletBadge'),'Sin conexión','warn');$('walletResult').textContent=e?.code===4001?'Conexión rechazada por el usuario.':'No se pudo establecer la conexión. Intenta desde una billetera compatible.';}
 finally{$('connectWallet').disabled=false;}
});
if(window.ethereum?.on){window.ethereum.on('accountsChanged',a=>{if(connected)updateWallet(a).catch(()=>{})});window.ethereum.on('chainChanged',()=>{if(connected)window.ethereum.request({method:'eth_accounts'}).then(updateWallet).catch(()=>{})});}
