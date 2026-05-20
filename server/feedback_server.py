"""
Feedback Server
---------------
Receives encrypted anonymous feedback payloads.
Verifies CA token, RSA signature, hash integrity.
Decrypts using ElGamal + AES.
Stores IDENTITY-FREE feedback on blockchain.
"""

import json
import os
import time

from crypto_math import sha256, mod_exp
from server.blockchain import Blockchain
from server.ca import verify_token
from Crypto.Cipher import AES

BASE_DIR       = os.path.dirname(os.path.abspath(__file__))
TEACHERS_FILE  = os.path.join(os.path.dirname(BASE_DIR), "teachers.json")
USED_TOKENS_FILE = os.path.join(BASE_DIR, "used_tokens.json")

# ── Global State ──────────────────────────────────────────────────────────────

blockchain   = Blockchain()
used_tokens  = set()

# ── ElGamal Server Keys ───────────────────────────────────────────────────────
# In production these would be generated and stored securely.
ELGAMAL_PRIVATE = (
    3686187890701524947334361052877344729733660411183105984512776366546002798818026810355949663117739721896135157629476359366941346196281195457224114331831670,
    8164186836270853308897667039923818428592318022159720554236368636553147875911501042163771791889381941236843243452218416208056151575714946178458234787405199
)
ELGAMAL_PUBLIC = (
    8164186836270853308897667039923818428592318022159720554236368636553147875911501042163771791889381941236843243452218416208056151575714946178458234787405199,
    2,
    8067852150826644006715089096103923213826332667804727532865507266192088560795744732229068738016293498853361032721941370677543415115676129612071441220006384
)

# ── Persistence ───────────────────────────────────────────────────────────────

def _load_used_tokens():
    global used_tokens
    if os.path.exists(USED_TOKENS_FILE):
        try:
            with open(USED_TOKENS_FILE) as f:
                used_tokens = set(json.load(f))
        except Exception:
            used_tokens = set()

def _save_used_tokens():
    with open(USED_TOKENS_FILE, "w") as f:
        json.dump(list(used_tokens), f)

_load_used_tokens()

# ── Teachers ──────────────────────────────────────────────────────────────────

def load_teachers():
    if os.path.exists(TEACHERS_FILE):
        with open(TEACHERS_FILE) as f:
            return json.load(f)
    return []

# ── Crypto Helpers ────────────────────────────────────────────────────────────

def _elgamal_decrypt(c1, c2):
    x, p = ELGAMAL_PRIVATE
    s     = mod_exp(c1, x, p)
    s_inv = mod_exp(s, p - 2, p)
    return (c2 * s_inv) % p

def _verify_signature(vote_hash, signature, pub_key):
    try:
        e, n = pub_key
        recovered = mod_exp(signature, e, n)
        return recovered == int(vote_hash, 16)
    except Exception as ex:
        print(f"[Server] Signature error: {ex}")
        return False

# ── Main Entry Point ──────────────────────────────────────────────────────────

def receive_feedback(payload):
    """
    Full verification pipeline. Returns (success: bool, message: str).
    On success, identity-free feedback is added to the blockchain.
    """
    required = ["token_cert", "encrypted_feedback", "aes_key", "hash", "signature"]
    if not all(k in payload for k in required):
        return False, "Invalid payload structure."

    token_cert = payload["token_cert"]
    token      = token_cert["token"]

    # 1. One-feedback-per-token enforcement
    token_hash = sha256(token)
    if token_hash in used_tokens:
        return False, "This token has already been used. Each student gets one token per session."

    # 2. Verify CA token (proves a real enrolled student — not who)
    if not verify_token(token_cert):
        return False, "Token verification failed — not issued by university CA."

    # 3. Verify hash integrity
    recalc_hash = sha256(payload["encrypted_feedback"])
    if recalc_hash != payload["hash"]:
        return False, "Hash mismatch — feedback integrity compromised."

    # 4. Verify RSA signature (proves same student who got token sent this)
    pub_key = token_cert["student_pub_key"]
    if not _verify_signature(payload["hash"], payload["signature"], pub_key):
        return False, "Signature invalid — feedback integrity compromised."

    # 5. Decrypt AES key via ElGamal
    try:
        c1, c2  = payload["aes_key"]
        key_int = _elgamal_decrypt(c1, c2)
        aes_key = key_int.to_bytes(16, "big")
    except Exception as ex:
        return False, f"Key decryption failed: {ex}"

    # 6. Decrypt feedback
    try:
        data      = bytes.fromhex(payload["encrypted_feedback"])
        nonce, ct = data[:16], data[16:]
        fb_json   = AES.new(aes_key, AES.MODE_EAX, nonce=nonce).decrypt(ct).decode()
        feedback  = json.loads(fb_json)
    except Exception as ex:
        return False, f"Feedback decryption failed: {ex}"

    # 7. Mark token as used BEFORE storing (prevents replay)
    used_tokens.add(token_hash)
    _save_used_tokens()

    # 8. Strip ALL identity — store only feedback content
    clean = {
        "teacher_id":       feedback.get("teacher_id"),
        "teacher_name":     feedback.get("teacher_name"),
        "course":           feedback.get("course"),
        "semester":         feedback.get("semester"),
        "overall_rating":   feedback.get("overall_rating"),
        "teaching_quality": feedback.get("teaching_quality"),
        "availability":     feedback.get("availability"),
        "course_content":   feedback.get("course_content"),
        "comments":         feedback.get("comments", ""),
        # No roll_no, no token, no pub_key — nothing traceable
    }

    blockchain.add_block(clean)
    return True, f"Feedback for {feedback.get('teacher_name')} recorded anonymously on blockchain."

# ── Admin Queries ─────────────────────────────────────────────────────────────

def get_aggregated_results():
    return blockchain.aggregate()

def get_feedback_for_teacher(teacher_id):
    return blockchain.get_feedback_for_teacher(teacher_id)

def verify_chain():
    return blockchain.verify()

def get_total_count():
    return len(blockchain.chain)
