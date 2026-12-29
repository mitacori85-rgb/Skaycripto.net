import json,tempfile,unittest,time
from pathlib import Path
from cryptography.exceptions import InvalidSignature
from credential import generate,challenge,sign,verify,b64,unb64
class Tests(unittest.TestCase):
 def setUp(self):
    self.tmp=tempfile.TemporaryDirectory();self.d=Path(self.tmp.name)
    self.password=b"not-a-real-password-test-only"
    self.key=self.d/"key";generate(self.key,self.password)
    self.ch=self.d/"challenge.json";self.proof=self.d/"proof.json"
    self.now=int(time.time());challenge(self.ch,self.now)
    sign(self.key/"private.pem",self.password,self.ch,self.proof,self.now)
 def tearDown(self):self.tmp.cleanup()
 def test_valid_and_replay(self):
    self.assertTrue(verify(self.key/"public.json",self.ch,self.proof,self.now))
    with self.assertRaises(FileExistsError):verify(self.key/"public.json",self.ch,self.proof,self.now)
 def test_expired(self):
    with self.assertRaises(ValueError):verify(self.key/"public.json",self.ch,self.proof,self.now+300)
 def test_modified_sig(self):
    p=json.loads(self.proof.read_text());s=bytearray(unb64(p["signature"],3309));s[0]^=1;p["signature"]=b64(s);self.proof.write_text(json.dumps(p))
    with self.assertRaises(InvalidSignature):verify(self.key/"public.json",self.ch,self.proof,self.now)
 def test_wrong_public_key(self):
    other=self.d/"other";generate(other,self.password)
    with self.assertRaises(ValueError):verify(other/"public.json",self.ch,self.proof,self.now)
 def test_modified_nonce(self):
    c=json.loads(self.ch.read_text());c["nonce"]="0"*64;self.ch.write_text(json.dumps(c))
    with self.assertRaises(InvalidSignature):verify(self.key/"public.json",self.ch,self.proof,self.now)
 def test_wrong_password(self):
    with self.assertRaises(ValueError):sign(self.key/"private.pem",b"wrong-password",self.ch,self.d/"bad",self.now)
 def test_no_overwrite(self):
    with self.assertRaises(FileExistsError):generate(self.key,self.password)
if __name__=="__main__":unittest.main()
