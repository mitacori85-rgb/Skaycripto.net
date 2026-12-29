# Credencial personal ML-DSA-65 (experimental)
Desde tu propio equipo, instala Python 3.12 y ejecuta en esta carpeta:
```sh
python -m venv .venv
# Activa el entorno virtual según tu sistema operativo.
python -m pip install -r requirements.txt
python credential.py generate credentials
python credential.py challenge challenge.json
python credential.py sign credentials/private.pem challenge.json proof.json
python credential.py verify credentials/public.json challenge.json proof.json
python -m unittest -q
```
La clave privada se guarda en PKCS#8 cifrado con tu contraseña. Nunca subas
`private.pem`, la contraseña ni tu frase MetaMask. El archivo público incluye
la huella SHA-256. Un verificador de confianza debe conservar el desafío
original y registrar previamente la clave pública auténtica; verificar el
archivo público entregado por un tercero no prueba su identidad.
El desafío expira en 5 minutos y su marcador local impide reutilizarlo en
el mismo verificador. No es una credencial registrada en FastAPI, no está
vinculada a MetaMask ni protege monedas o transferencias en cadena.
