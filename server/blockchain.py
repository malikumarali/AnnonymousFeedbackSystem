"""
Blockchain
----------
Each block stores one anonymous feedback entry.
SHA-256 chained — any deletion or tampering breaks the chain and is detectable.
"""

import hashlib
import json
import os
import time

BASE_DIR  = os.path.dirname(os.path.abspath(__file__))
DB_FILE   = os.path.join(BASE_DIR, "feedback_chain.json")
BAK_FILE  = os.path.join(BASE_DIR, "feedback_chain_backup.json")


class Blockchain:
    def __init__(self):
        self.chain = []
        self._load()

    # ── Persistence ──────────────────────────────────────────────────────────

    def _load(self):
        if os.path.exists(DB_FILE):
            try:
                with open(DB_FILE) as f:
                    self.chain = json.load(f)
            except Exception:
                self.chain = []

    def _save(self):
        with open(DB_FILE, "w") as f:
            json.dump(self.chain, f, indent=4)
        with open(BAK_FILE, "w") as f:
            json.dump(self.chain, f, indent=4)

    # ── Block Operations ─────────────────────────────────────────────────────

    def _hash_block(self, block_without_hash):
        raw = json.dumps(block_without_hash, sort_keys=True)
        return hashlib.sha256(raw.encode()).hexdigest()

    def add_block(self, data: dict):
        prev_hash = self.chain[-1]["hash"] if self.chain else "0" * 64
        block = {
            "index":     len(self.chain),
            "data":      data,
            "prev":      prev_hash,
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        block["hash"] = self._hash_block(block)
        self.chain.append(block)
        self._save()
        return block

    # ── Verification ─────────────────────────────────────────────────────────

    def verify(self):
        for i, block in enumerate(self.chain):
            b = block.copy()
            stored_hash = b.pop("hash")
            if self._hash_block(b) != stored_hash:
                return False, f"Block {i} hash mismatch — data was tampered."
            if i > 0 and block["prev"] != self.chain[i - 1]["hash"]:
                return False, f"Block {i} prev-link broken — block was deleted or reordered."
        return True, "Chain intact."

    # ── Query ─────────────────────────────────────────────────────────────────

    def get_all_feedback(self):
        return [b["data"] for b in self.chain]

    def get_feedback_for_teacher(self, teacher_id):
        return [b["data"] for b in self.chain if b["data"].get("teacher_id") == teacher_id]

    def aggregate(self):
        """Returns {teacher_id: {count, avg_rating, ratings[], comments[]}}"""
        results = {}
        for entry in self.get_all_feedback():
            tid = entry.get("teacher_id", "unknown")
            if tid not in results:
                results[tid] = {"count": 0, "ratings": [], "comments": [],
                                "teaching_quality": [], "availability": [],
                                "course_content": []}
            results[tid]["count"] += 1
            results[tid]["ratings"].append(entry.get("overall_rating", 0))
            if entry.get("comments"):
                results[tid]["comments"].append(entry["comments"])
            for k in ("teaching_quality", "availability", "course_content"):
                if entry.get(k):
                    results[tid][k].append(entry[k])

        # Compute averages
        for tid, data in results.items():
            data["avg_rating"]          = round(sum(data["ratings"]) / len(data["ratings"]), 2) if data["ratings"] else 0
            data["avg_teaching"]        = round(sum(data["teaching_quality"]) / len(data["teaching_quality"]), 2) if data["teaching_quality"] else 0
            data["avg_availability"]    = round(sum(data["availability"]) / len(data["availability"]), 2) if data["availability"] else 0
            data["avg_course_content"]  = round(sum(data["course_content"]) / len(data["course_content"]), 2) if data["course_content"] else 0
        return results
