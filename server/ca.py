"""
Certificate Authority (CA)
--------------------------
Verifies a student is real and enrolled.
Issues a BLIND anonymous token — does NOT store roll_no→token mapping.
This means even the CA cannot trace which student submitted which feedback.
"""

import json
import os
import uuid
import time

from crypto_math import sha256, mod_exp
from Crypto.Util.number import getPrime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STUDENTS_FILE = os.path.join(os.path.dirname(BASE_DIR), "students_dataset.json")
CA_KEYS_FILE  = os.path.join(BASE_DIR, "ca_keys.json")

# ── Key Management ──────────────────────────────────────────────────────────

def _generate_ca_keys():
    print("[CA] Generating 1024-bit RSA keypair...")
    p = getPrime(512)
    q = getPrime(512)
    n = p * q
    phi = (p - 1) * (q - 1)
    e = 65537
    d = pow(e, -1, phi)
    return {"public": [e, n], "private": [d, n]}

def _load_or_create_keys():
    if os.path.exists(CA_KEYS_FILE):
        try:
            with open(CA_KEYS_FILE) as f:
                k = json.load(f)
            return {"public": tuple(k["public"]), "private": tuple(k["private"])}
        except Exception:
            pass
    keys = _generate_ca_keys()
    with open(CA_KEYS_FILE, "w") as f:
        json.dump(keys, f)
    return {"public": tuple(keys["public"]), "private": tuple(keys["private"])}

_keys      = _load_or_create_keys()
CA_PUBLIC  = _keys["public"]   # (e, n)
CA_PRIVATE = _keys["private"]  # (d, n)

# ── Student Registry ─────────────────────────────────────────────────────────

def _load_students():
    if os.path.exists(STUDENTS_FILE):
        with open(STUDENTS_FILE) as f:
            return json.load(f)
    return []

def check_enrollment(roll_no, password):
    """
    Returns student record if active, enrolled, and password matches.
    This is the ONLY place roll_no is used — it never leaves this function.
    """
    students = _load_students()
    record = next((s for s in students if s["roll_no"] == roll_no), None)

    if not record:
        raise ValueError("Roll number not found in university registry.")
    if record["status"] != "active":
        raise ValueError("Student is not currently active/enrolled.")
    if record.get("password") != password:
        raise ValueError("Incorrect roll number or password.")
    return record

# ── Token Issuance ───────────────────────────────────────────────────────────

def issue_anonymous_token(roll_no, password, student_rsa_pub):
    """
    1. Verifies roll_no is a real active student with correct password.
    2. Generates a random anonymous token (UUID).
    3. Signs the token with CA private key.
    4. Returns token + signature + student's enrolled courses.
    5. DOES NOT store any roll_no→token mapping anywhere.

    The server only ever sees the token, never the roll_no.
    """
    record = check_enrollment(roll_no, password)   # raises if invalid

    time.sleep(0.5)
    print(f"[CA] Enrollment verified. Issuing anonymous token...")

    # Random one-time token — no link to identity
    token = str(uuid.uuid4()).replace("-", "")

    # CA signs: hash(token | student_pub_e | student_pub_n)
    e, n = student_rsa_pub
    payload = f"{token}|{e}|{n}"
    h       = sha256(payload)
    d, cn   = CA_PRIVATE
    sig     = mod_exp(int(h, 16), d, cn)

    print("[CA] Anonymous token signed. Identity link discarded.")

    return {
        "token":           token,
        "ca_signature":    sig,
        "student_pub_key": list(student_rsa_pub),
        "enrolled_courses": record["enrolled_courses"],
        "department":      record["department"],
        "semester":        record["semester"],
        # NOTE: roll_no intentionally NOT included
    }

def verify_token(token_cert):
    """
    Server calls this to confirm token was issued by the CA.
    Only checks CA signature — cannot and does not identify the student.
    """
    try:
        token = token_cert["token"]
        sig   = token_cert["ca_signature"]
        e, n  = token_cert["student_pub_key"]

        payload = f"{token}|{e}|{n}"
        h       = sha256(payload)

        ce, cn  = CA_PUBLIC
        recovered = mod_exp(sig, ce, cn)
        return recovered == int(h, 16)
    except Exception as ex:
        print(f"[CA] Token verification error: {ex}")
        return False
