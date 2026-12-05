from jose import jwt

SUB = "sub"
EXP = "exp"
IAT = "iat"
JTI = "jti"
ALGORITHM = "HS256"

def _create_access_token(payload: dict):
    # payload[EXP] = udpate
    return jwt.encode(payload=payload, algorithm=ALGORITHM)

