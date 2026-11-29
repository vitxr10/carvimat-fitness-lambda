"""Gera um JWT de desenvolvimento igual ao que a Lambda User deve emitir.

Uso: python scripts/token_dev.py <user_id> [segredo]
O segredo padrão é o JWT_SECRET do ambiente.
"""
import os
import sys
import time

import jwt

user_id = sys.argv[1] if len(sys.argv) > 1 else "7"
secret = sys.argv[2] if len(sys.argv) > 2 else os.environ["JWT_SECRET"]
print(jwt.encode({"sub": str(user_id), "exp": int(time.time()) + 12 * 3600}, secret, algorithm="HS256"))
