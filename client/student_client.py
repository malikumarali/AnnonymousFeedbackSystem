"""
Student Client
--------------
Handles the full anonymous feedback submission pipeline:
1. RSA key generation
2. Enrolment verification + anonymous token from CA
3. Feedback encryption (AES) + key wrapping (ElGamal)
4. RSA signature on feedback hash
5. Submission to server
"""

import json
import os
import sys

from Crypto.Random import get_random_bytes
from Crypto.Cipher import AES
from Crypto.Util.number import getPrime

from crypto_math import sha256, mod_exp
from server.ca import issue_anonymous_token
from server.feedback_server import receive_feedback

# ── ElGamal Server Public Key (known to all clients) ─────────────────────────
ELGAMAL_PUB = (
    8164186836270853308897667039923818428592318022159720554236368636553147875911501042163771791889381941236843243452218416208056151575714946178458234787405199,
    2,
    8067852150826644006715089096103923213826332667804727532865507266192088560795744732229068738016293498853361032721941370677543415115676129612071441220006384
)

# ── RSA ───────────────────────────────────────────────────────────────────────

def generate_rsa_keys():
    p = getPrime(512)
    q = getPrime(512)
    n = p * q
    phi = (p - 1) * (q - 1)
    e = 65537
    d = pow(e, -1, phi)
    return {"public": (e, n), "private": (d, n)}

def rsa_sign(hash_hex, priv):
    d, n = priv
    return mod_exp(int(hash_hex, 16), d, n)

# ── AES ───────────────────────────────────────────────────────────────────────

def aes_encrypt(data_str, key):
    cipher = AES.new(key, AES.MODE_EAX)
    ct, _  = cipher.encrypt_and_digest(data_str.encode())
    return cipher.nonce + ct

# ── ElGamal ──────────────────────────────────────────────────────────────────

def elgamal_encrypt(m_int, pub):
    p, g, h = pub
    k  = 5   # ephemeral key (randomise in production)
    c1 = mod_exp(g, k, p)
    c2 = (m_int * mod_exp(h, k, p)) % p
    return (c1, c2)

# ── Student Session ───────────────────────────────────────────────────────────

class StudentSession:
    """
    Encapsulates one anonymous feedback session.
    After __init__, the roll_no is no longer needed or stored.
    """

    def __init__(self, roll_no, password, status_callback=None):
        self._cb = status_callback or print

        self._cb("Generating RSA session keys...")
        self.rsa = generate_rsa_keys()

        self._cb("Contacting Certificate Authority...")
        try:
            self.token_cert = issue_anonymous_token(roll_no, password, self.rsa["public"])
        except ValueError as ex:
            raise ValueError(str(ex))

        self.enrolled_courses = self.token_cert["enrolled_courses"]
        self.department       = self.token_cert["department"]
        self.semester         = self.token_cert["semester"]

        self._cb("Anonymous token received. Identity link discarded by CA.")
        # roll_no is NOT stored anywhere in this object

    def submit_feedback(self, feedback_dict):
        """
        Encrypts and signs feedback, then sends to server.
        Returns (success: bool, message: str).
        """
        self._cb("Encrypting feedback...")

        # 1. AES encrypt the feedback JSON
        aes_key           = get_random_bytes(16)
        fb_json           = json.dumps(feedback_dict)
        encrypted_fb      = aes_encrypt(fb_json, aes_key)
        encrypted_fb_hex  = encrypted_fb.hex()

        # 2. Wrap AES key with ElGamal (server's public key)
        enc_key = elgamal_encrypt(int.from_bytes(aes_key, "big"), ELGAMAL_PUB)

        # 3. Hash the encrypted feedback
        fb_hash = sha256(encrypted_fb_hex)

        # 4. Sign hash with student's RSA private key
        signature = rsa_sign(fb_hash, self.rsa["private"])

        # 5. Build payload — no roll_no anywhere
        payload = {
            "token_cert":           self.token_cert,
            "encrypted_feedback":   encrypted_fb_hex,
            "aes_key":              enc_key,
            "hash":                 fb_hash,
            "signature":            signature,
        }

        self._cb("Submitting anonymous feedback to server...")
        return receive_feedback(payload)
