# orchestrator/gen_jwks.py
from jwcrypto import jwk
from pathlib import Path
import json

priv_path = Path(__file__).parent / "keys" / "private_key.pem"
jwks_path = Path(__file__).parent / "keys" / "jwks.json"

# Load private key and derive public JWK
priv = jwk.JWK.from_pem(priv_path.read_bytes())
pub_dict = json.loads(priv.export_public())  # {'kty': 'RSA', 'n': '...', 'e': 'AQAB'}

# Compute RFC 7638 thumbprint to use as kid (stable, deterministic)
kid = priv.thumbprint()

# Attach kid to the public JWK
pub_dict["kid"] = kid
pub_dict["use"] = "sig"
pub_dict["alg"] = "RS256"

jwks = {"keys": [pub_dict]}
jwks_path.write_text(json.dumps(jwks, indent=2))
print("Wrote:", jwks_path)
print("kid:", kid)

