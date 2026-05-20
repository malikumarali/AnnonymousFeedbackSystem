import hashlib

def mod_exp(base, exp, mod):
    """Fast modular exponentiation."""
    return pow(base, exp, mod)

def sha256(data):
    """Returns hex digest of SHA-256 hash."""
    if isinstance(data, str):
        data = data.encode()
    return hashlib.sha256(data).hexdigest()
