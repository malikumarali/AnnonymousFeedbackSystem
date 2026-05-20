"""
Messaging System
----------------
Secure RSA-encrypted messaging on a separate blockchain.

Flow:
  Teacher → Admin : teacher sends a message, encrypted with admin's RSA public key.
  Admin  → Student: admin sends a message, encrypted with a per-student RSA session key
                    (students expose a public key when they open the Inbox tab).

Every message is a block on the messaging_chain:
  {
    "type":       "teacher_to_admin" | "admin_to_student",
    "from_id":    sender id (teacher id or "ADMIN"),
    "to_id":      recipient id (teacher id for admin, roll_no for student),
    "subject":    plaintext subject,
    "ciphertext": hex-encoded RSA-encrypted payload,
    "timestamp":  ISO string,
    "prev":       previous block hash,
    "hash":       this block's SHA-256 hash
  }

RSA encryption here uses OAEP padding via pycryptodome (not the bare textbook
mod_exp used elsewhere) so it is actually secure.
"""

import hashlib
import json
import os
import time

from Crypto.PublicKey import RSA
from Crypto.Cipher import PKCS1_OAEP, AES
from Crypto.Random import get_random_bytes

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CHAIN_FILE = os.path.join(BASE_DIR, "messaging_chain.json")
KEYS_DIR   = os.path.join(BASE_DIR, "msg_keys")

os.makedirs(KEYS_DIR, exist_ok=True)


# ── Key Management ────────────────────────────────────────────────────────────

def _key_path(identity: str) -> str:
    safe = identity.replace("/", "_").replace("\\", "_")
    return os.path.join(KEYS_DIR, f"{safe}.json")


def generate_rsa_keypair(bits: int = 2048) -> dict:
    key = RSA.generate(bits)
    return {
        "public":  key.publickey().export_key("PEM").decode(),
        "private": key.export_key("PEM").decode(),
    }


def save_keypair(identity: str, keypair: dict):
    with open(_key_path(identity), "w") as f:
        json.dump(keypair, f)


def load_keypair(identity: str) -> dict | None:
    p = _key_path(identity)
    if not os.path.exists(p):
        return None
    with open(p) as f:
        return json.load(f)


def get_or_create_keypair(identity: str) -> dict:
    kp = load_keypair(identity)
    if kp is None:
        kp = generate_rsa_keypair()
        save_keypair(identity, kp)
    return kp


def get_public_key(identity: str) -> str | None:
    kp = load_keypair(identity)
    return kp["public"] if kp else None


# ── RSA-OAEP Encryption / Decryption ─────────────────────────────────────────

def rsa_encrypt(plaintext: str, public_key_pem: str) -> str:
    """
    Hybrid encryption: random AES-256 key encrypts the message,
    then AES key is RSA-OAEP encrypted.
    Returns hex string: [2-byte AES-key-ciphertext-length][RSA(AES key)][AES-GCM(msg)]
    """
    aes_key = get_random_bytes(32)
    # Encrypt message with AES-GCM
    cipher_aes = AES.new(aes_key, AES.MODE_GCM)
    ct, tag = cipher_aes.encrypt_and_digest(plaintext.encode())
    # Encrypt AES key with RSA-OAEP
    pub = RSA.import_key(public_key_pem)
    cipher_rsa = PKCS1_OAEP.new(pub)
    enc_key = cipher_rsa.encrypt(aes_key)
    # Pack: 2-byte len of enc_key | enc_key | nonce(16) | tag(16) | ct
    packed = (
        len(enc_key).to_bytes(2, "big") +
        enc_key +
        cipher_aes.nonce +
        tag +
        ct
    )
    return packed.hex()


def rsa_decrypt(ciphertext_hex: str, private_key_pem: str) -> str:
    """Reverse of rsa_encrypt."""
    data = bytes.fromhex(ciphertext_hex)
    key_len = int.from_bytes(data[:2], "big")
    enc_key = data[2: 2 + key_len]
    nonce   = data[2 + key_len: 2 + key_len + 16]
    tag     = data[2 + key_len + 16: 2 + key_len + 32]
    ct      = data[2 + key_len + 32:]
    # Decrypt AES key
    priv = RSA.import_key(private_key_pem)
    aes_key = PKCS1_OAEP.new(priv).decrypt(enc_key)
    # Decrypt message
    plaintext = AES.new(aes_key, AES.MODE_GCM, nonce=nonce).decrypt_and_verify(ct, tag)
    return plaintext.decode()


# ── Messaging Blockchain ──────────────────────────────────────────────────────

class MessagingChain:

    def __init__(self):
        self.chain = []
        self._load()

    def _load(self):
        if os.path.exists(CHAIN_FILE):
            try:
                with open(CHAIN_FILE) as f:
                    self.chain = json.load(f)
            except Exception:
                self.chain = []

    def _save(self):
        with open(CHAIN_FILE, "w") as f:
            json.dump(self.chain, f, indent=2)

    def _hash_block(self, block_no_hash: dict) -> str:
        raw = json.dumps(block_no_hash, sort_keys=True)
        return hashlib.sha256(raw.encode()).hexdigest()

    def _add(self, record: dict) -> dict:
        prev = self.chain[-1]["hash"] if self.chain else "0" * 64
        block = {**record, "prev": prev, "timestamp": time.strftime("%Y-%m-%d %H:%M:%S")}
        block["hash"] = self._hash_block(block)
        self.chain.append(block)
        self._save()
        return block

    def verify(self) -> tuple[bool, str]:
        for i, b in enumerate(self.chain):
            bc = b.copy()
            stored = bc.pop("hash")
            if self._hash_block(bc) != stored:
                return False, f"Block {i} hash mismatch — tampered."
            if i > 0 and b["prev"] != self.chain[i - 1]["hash"]:
                return False, f"Block {i} prev-link broken."
        return True, f"Messaging chain intact. {len(self.chain)} block(s)."

    # ── Teacher → Admin ───────────────────────────────────────────────────────

    def send_teacher_to_admin(self, teacher_id: str, teacher_name: str,
                               subject: str, message: str) -> tuple[bool, str]:
        admin_pub = get_public_key("ADMIN")
        if admin_pub is None:
            return False, "Admin has no RSA key yet. Ask admin to open the messaging panel first."
        ciphertext = rsa_encrypt(message, admin_pub)
        self._add({
            "type":         "teacher_to_admin",
            "from_id":      teacher_id,
            "from_name":    teacher_name,
            "to_id":        "ADMIN",
            "subject":      subject,
            "ciphertext":   ciphertext,
        })
        return True, "Message encrypted with admin's public key and stored on blockchain."

    def send_admin_to_student(self, roll_no: str, subject: str,
                               message: str) -> tuple[bool, str]:
        student_pub = get_public_key(roll_no)
        if student_pub is None:
            return False, f"No public key registered for {roll_no}. Student must open the Inbox tab first."
        ciphertext = rsa_encrypt(message, student_pub)
        self._add({
            "type":         "admin_to_student",
            "from_id":      "ADMIN",
            "from_name":    "Admin",
            "to_id":        roll_no,
            "subject":      subject,
            "ciphertext":   ciphertext,
        })
        return True, f"Message encrypted with {roll_no}'s public key and stored on blockchain."

    def send_admin_to_teacher(self, teacher_id: str, subject: str,
                               message: str) -> tuple[bool, str]:
        teacher_pub = get_public_key(teacher_id)
        if teacher_pub is None:
            return False, f"No public key registered for {teacher_id}. Teacher must open the messaging portal first."
        ciphertext = rsa_encrypt(message, teacher_pub)
        self._add({
            "type":         "admin_to_teacher",
            "from_id":      "ADMIN",
            "from_name":    "Admin",
            "to_id":        teacher_id,
            "subject":      subject,
            "ciphertext":   ciphertext,
        })
        return True, f"Message encrypted with {teacher_id}'s public key and stored on blockchain."

    # ── Read (decrypt) ────────────────────────────────────────────────────────

    def get_admin_inbox(self) -> list[dict]:
        """Return all teacher→admin messages, decrypted."""
        priv = load_keypair("ADMIN")
        if priv is None:
            return []
        msgs = []
        for b in self.chain:
            if b.get("type") == "teacher_to_admin":
                try:
                    plain = rsa_decrypt(b["ciphertext"], priv["private"])
                except Exception:
                    plain = "[decryption failed]"
                msgs.append({
                    "from_name":  b.get("from_name", b["from_id"]),
                    "from_id":    b["from_id"],
                    "subject":    b["subject"],
                    "message":    plain,
                    "timestamp":  b["timestamp"],
                    "block_hash": b["hash"][:16] + "…",
                })
        return msgs

    def get_teacher_inbox(self, teacher_id: str) -> list[dict]:
        """Return all admin→teacher messages for teacher_id, decrypted."""
        kp = load_keypair(teacher_id)
        if kp is None:
            return []
        msgs = []
        for b in self.chain:
            if b.get("type") == "admin_to_teacher" and b.get("to_id") == teacher_id:
                try:
                    plain = rsa_decrypt(b["ciphertext"], kp["private"])
                except Exception:
                    plain = "[decryption failed]"
                msgs.append({
                    "from_name":  "Admin",
                    "subject":    b["subject"],
                    "message":    plain,
                    "timestamp":  b["timestamp"],
                    "block_hash": b["hash"][:16] + "…",
                })
        return msgs

    def get_student_inbox(self, roll_no: str) -> list[dict]:
        """Return all admin→student messages for roll_no, decrypted."""
        kp = load_keypair(roll_no)
        if kp is None:
            return []
        msgs = []
        for b in self.chain:
            if b.get("type") == "admin_to_student" and b.get("to_id") == roll_no:
                try:
                    plain = rsa_decrypt(b["ciphertext"], kp["private"])
                except Exception:
                    plain = "[decryption failed]"
                msgs.append({
                    "from_name":  "Admin",
                    "subject":    b["subject"],
                    "message":    plain,
                    "timestamp":  b["timestamp"],
                    "block_hash": b["hash"][:16] + "…",
                })
        return msgs

    def get_teacher_sent(self, teacher_id: str) -> list[dict]:
        """Return sent messages for a teacher (ciphertext only — they can't decrypt admin inbox)."""
        return [
            {
                "subject":    b["subject"],
                "timestamp":  b["timestamp"],
                "block_hash": b["hash"][:16] + "…",
            }
            for b in self.chain
            if b.get("type") == "teacher_to_admin" and b.get("from_id") == teacher_id
        ]


# ── Module-level singleton ────────────────────────────────────────────────────
msg_chain = MessagingChain()
