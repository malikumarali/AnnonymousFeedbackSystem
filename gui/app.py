"""
Anonymous Teacher Feedback System — GUI
----------------------------------------
Runs a Tkinter app with two tabs:
  • Student Portal  — submit anonymous feedback
  • Admin Dashboard — view results, verify blockchain
"""

import sys
import os
import json
import threading
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext

# ── Path setup ────────────────────────────────────────────────────────────────
ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from server.feedback_server import (
    load_teachers, get_aggregated_results,
    get_feedback_for_teacher, verify_chain, get_total_count
)
from client.student_client import StudentSession
from server.messaging import (
    msg_chain, get_or_create_keypair, get_public_key,
    rsa_encrypt, rsa_decrypt, load_keypair
)

# ── Scroll Helpers ─────────────────────────────────────────────────────────────

def _install_scroll_handlers(canvas, inner, window_item):
    def _update_scrollregion(_=None):
        canvas.configure(scrollregion=canvas.bbox("all"))

    def _on_mousewheel(event):
        if event.num == 4:
            canvas.yview_scroll(-1, "units")
        elif event.num == 5:
            canvas.yview_scroll(1, "units")
        else:
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def _bind(_=None):
        canvas.bind_all("<MouseWheel>", _on_mousewheel)
        canvas.bind_all("<Button-4>", _on_mousewheel)
        canvas.bind_all("<Button-5>", _on_mousewheel)

    def _unbind(_=None):
        canvas.unbind_all("<MouseWheel>")
        canvas.unbind_all("<Button-4>")
        canvas.unbind_all("<Button-5>")

    inner.bind("<Configure>", _update_scrollregion)
    canvas.bind("<Configure>", lambda e: canvas.itemconfig(window_item, width=e.width))
    canvas.bind("<Enter>", _bind)
    canvas.bind("<Leave>", _unbind)

# ── Color Palette ─────────────────────────────────────────────────────────────
C = {
    "bg":        "#0F1117",
    "surface":   "#1A1D27",
    "surface2":  "#252836",
    "border":    "#2E3245",
    "accent":    "#4F8EF7",
    "accent2":   "#3DD6A3",
    "warn":      "#F7C84F",
    "danger":    "#F75B5B",
    "text":      "#E8EAF0",
    "muted":     "#7B82A0",
    "green":     "#3DD6A3",
    "star_on":   "#F7C84F",
    "star_off":  "#2E3245",
}

FONT_H1    = ("Helvetica", 20, "bold")
FONT_H2    = ("Helvetica", 14, "bold")
FONT_H3    = ("Helvetica", 11, "bold")
FONT_BODY  = ("Helvetica", 10)
FONT_SMALL = ("Helvetica", 9)
FONT_MONO  = ("Courier", 9)


# ══════════════════════════════════════════════════════════════════════════════
#  Reusable Widgets
# ══════════════════════════════════════════════════════════════════════════════

class Card(tk.Frame):
    def __init__(self, parent, **kw):
        super().__init__(parent, bg=C["surface"], relief="flat",
                         highlightbackground=C["border"], highlightthickness=1, **kw)


class Label(tk.Label):
    def __init__(self, parent, text="", style="body", **kw):
        styles = {
            "h1":    dict(font=FONT_H1,    fg=C["text"],   bg=C["bg"]),
            "h2":    dict(font=FONT_H2,    fg=C["text"],   bg=C["surface"]),
            "h3":    dict(font=FONT_H3,    fg=C["text"],   bg=C["surface"]),
            "body":  dict(font=FONT_BODY,  fg=C["text"],   bg=C["surface"]),
            "muted": dict(font=FONT_SMALL, fg=C["muted"],  bg=C["surface"]),
            "accent":dict(font=FONT_BODY,  fg=C["accent"], bg=C["surface"]),
            "green": dict(font=FONT_BODY,  fg=C["green"],  bg=C["surface"]),
            "danger":dict(font=FONT_BODY,  fg=C["danger"], bg=C["surface"]),
            "warn":  dict(font=FONT_BODY,  fg=C["warn"],   bg=C["surface"]),
        }
        cfg = styles.get(style, styles["body"])
        cfg.update(kw)
        super().__init__(parent, text=text, **cfg)


class PrimaryBtn(tk.Button):
    def __init__(self, parent, text, command, **kw):
        super().__init__(parent, text=text, command=command,
                         bg=C["accent"], fg="white", font=FONT_H3,
                         relief="flat", cursor="hand2",
                         padx=20, pady=8,
                         activebackground="#3a72d4",
                         activeforeground="white", **kw)


class SecondaryBtn(tk.Button):
    def __init__(self, parent, text, command, **kw):
        super().__init__(parent, text=text, command=command,
                         bg=C["surface2"], fg=C["text"], font=FONT_BODY,
                         relief="flat", cursor="hand2",
                         padx=14, pady=6,
                         activebackground=C["border"],
                         activeforeground=C["text"], **kw)


class Entry(tk.Entry):
    def __init__(self, parent, **kw):
        super().__init__(parent, bg=C["surface2"], fg=C["text"],
                         insertbackground=C["text"], relief="flat",
                         font=FONT_BODY,
                         highlightbackground=C["border"],
                         highlightcolor=C["accent"],
                         highlightthickness=1, **kw)


class StarRating(tk.Frame):
    """Clickable 5-star rating widget."""
    def __init__(self, parent, label="", **kw):
        super().__init__(parent, bg=C["surface"], **kw)
        self.value = tk.IntVar(value=0)
        self._stars = []

        if label:
            tk.Label(self, text=label, font=FONT_SMALL, fg=C["muted"],
                     bg=C["surface"], width=18, anchor="w").pack(side="left")

        for i in range(1, 6):
            btn = tk.Label(self, text="★", font=("Helvetica", 18),
                           fg=C["star_off"], bg=C["surface"], cursor="hand2")
            btn.pack(side="left", padx=1)
            btn.bind("<Button-1>", lambda e, v=i: self._set(v))
            btn.bind("<Enter>",    lambda e, v=i: self._hover(v))
            btn.bind("<Leave>",    lambda e: self._render())
            self._stars.append(btn)

    def _set(self, v):
        self.value.set(v)
        self._render()

    def _hover(self, v):
        for i, s in enumerate(self._stars):
            s.config(fg=C["star_on"] if i < v else C["star_off"])

    def _render(self):
        v = self.value.get()
        for i, s in enumerate(self._stars):
            s.config(fg=C["star_on"] if i < v else C["star_off"])

    def get(self):
        return self.value.get()


class StatusBar(tk.Frame):
    """Animated status messages at bottom of panels."""
    def __init__(self, parent, **kw):
        super().__init__(parent, bg=C["surface2"], height=32, **kw)
        self.lbl = tk.Label(self, text="", font=FONT_SMALL,
                            fg=C["muted"], bg=C["surface2"])
        self.lbl.pack(side="left", padx=12, pady=6)
        self._dots = 0
        self._anim = False

    def set(self, msg, color="muted", animate=False):
        self._anim = animate
        self.lbl.config(text=msg, fg=C.get(color, C["muted"]))
        if animate:
            self._tick()

    def _tick(self):
        if not self._anim:
            return
        self._dots = (self._dots + 1) % 4
        current = self.lbl.cget("text").rstrip(".")
        self.lbl.config(text=current + "." * self._dots)
        self.after(400, self._tick)

    def clear(self):
        self._anim = False
        self.lbl.config(text="")


# ══════════════════════════════════════════════════════════════════════════════
#  Student Portal
# ══════════════════════════════════════════════════════════════════════════════

class StudentPortal(tk.Frame):

    def __init__(self, parent):
        super().__init__(parent, bg=C["bg"])
        self._session    = None
        self._teachers   = []
        self._success_card = None
        self._build()

    def _build(self):
        # ── Header ────────────────────────────────────────────────────────────
        hdr = tk.Frame(self, bg=C["bg"], pady=20)
        hdr.pack(fill="x", padx=30)
        tk.Label(hdr, text="🎓  Student Feedback Portal",
                 font=FONT_H1, fg=C["text"], bg=C["bg"]).pack(anchor="w")
        tk.Label(hdr, text="Your identity is cryptographically hidden. "
                           "Even the university cannot trace this back to you.",
                 font=FONT_SMALL, fg=C["muted"], bg=C["bg"]).pack(anchor="w", pady=(2,0))

        # ── Step 1: Authentication ────────────────────────────────────────────
        self._auth_card = Card(self)
        self._auth_card.pack(fill="x", padx=30, pady=(0, 14))
        self._build_auth(self._auth_card)

        # ── Step 2: Feedback Form (hidden until authenticated) ────────────────
        self._form_card = Card(self)
        self._form_card.pack(fill="x", padx=30, pady=(0, 14))
        self._form_card.pack_forget()
        self._build_form(self._form_card)

        # ── Status ────────────────────────────────────────────────────────────
        self._status = StatusBar(self)
        self._status.pack(fill="x", padx=30, pady=(0, 20))

    # ── Auth Panel ────────────────────────────────────────────────────────────

    def _build_auth(self, card):
        pad = dict(padx=20, pady=10)
        tk.Label(card, text="Step 1 — Verify Enrollment",
                 font=FONT_H2, fg=C["accent"], bg=C["surface"]).pack(anchor="w", **pad)

        row = tk.Frame(card, bg=C["surface"])
        row.pack(fill="x", padx=20, pady=(0, 12))

        tk.Label(row, text="Roll Number", font=FONT_SMALL,
                 fg=C["muted"], bg=C["surface"]).pack(anchor="w")
        self._roll_entry = Entry(row, width=28)
        self._roll_entry.pack(side="left", pady=(4,0))
        self._roll_entry.insert(0, "e.g. FA21-BCE-001")
        self._roll_entry.bind("<FocusIn>",  self._clear_hint)
        self._roll_entry.bind("<FocusOut>", self._restore_hint)

        row2 = tk.Frame(card, bg=C["surface"])
        row2.pack(fill="x", padx=20, pady=(0, 16))
        tk.Label(row2, text="Password", font=FONT_SMALL,
                 fg=C["muted"], bg=C["surface"]).pack(anchor="w")
        self._pw_entry = Entry(row2, show="●", width=28)
        self._pw_entry.pack(side="left", pady=(4,0))

        PrimaryBtn(row2, "Verify & Get Token", self._authenticate).pack(
            side="left", padx=(12,0), pady=(4,0))

        # Privacy notice
        note = tk.Frame(card, bg=C["surface2"],
                        highlightbackground=C["border"], highlightthickness=1)
        note.pack(fill="x", padx=20, pady=(0,16))
        tk.Label(note, text="🔒  Privacy Guarantee",
                 font=FONT_H3, fg=C["green"], bg=C["surface2"]).pack(anchor="w", padx=12, pady=(8,2))
        tk.Label(note,
                 text="The CA verifies your roll number then issues a random anonymous token.\n"
                      "Your roll number is NEVER sent to the feedback server.\n"
                      "No mapping between your identity and your feedback is stored anywhere.",
                 font=FONT_SMALL, fg=C["muted"], bg=C["surface2"],
                 justify="left").pack(anchor="w", padx=12, pady=(0,8))

    def _clear_hint(self, e):
        if self._roll_entry.get().startswith("e.g."):
            self._roll_entry.delete(0, "end")
            self._roll_entry.config(fg=C["text"])

    def _restore_hint(self, e):
        if not self._roll_entry.get():
            self._roll_entry.insert(0, "e.g. FA21-BCE-001")
            self._roll_entry.config(fg=C["muted"])

    def _authenticate(self):
        roll = self._roll_entry.get().strip()
        password = self._pw_entry.get()
        if roll.startswith("e.g.") or not roll:
            self._status.set("Please enter your roll number.", "danger")
            return
        if not password:
            self._status.set("Please enter your password.", "danger")
            return
        self._status.set("Contacting Certificate Authority", "warn", animate=True)
        threading.Thread(target=self._do_auth, args=(roll, password), daemon=True).start()

    def _do_auth(self, roll, password):
        try:
            self._session = StudentSession(roll, password, status_callback=lambda m: self._status.set(m, "muted"))
            self._teachers = load_teachers()
            self.after(0, self._on_auth_success)
        except ValueError as ex:
            self.after(0, lambda ex=ex: self._status.set(str(ex), "danger"))
        except Exception as ex:
            self.after(0, lambda ex=ex: self._status.set(f"Error: {ex}", "danger"))

    def _on_auth_success(self):
        self._status.set("✓  Anonymous token issued. Identity discarded by CA.", "green")
        self._auth_card.pack_forget()
        self._populate_form()
        self._form_card.pack(fill="x", padx=30, pady=(0, 14))

    # ── Feedback Form ─────────────────────────────────────────────────────────

    def _build_form(self, card):
        pad = dict(padx=20, pady=8)
        # Header with logout
        hdr_row = tk.Frame(card, bg=C["surface"])
        hdr_row.pack(fill="x", padx=20, pady=(16, 0))
        tk.Label(hdr_row, text="Step 2 — Submit Anonymous Feedback",
                 font=FONT_H2, fg=C["accent"], bg=C["surface"]).pack(side="left")
        SecondaryBtn(hdr_row, "🚪  Logout", self._logout).pack(side="right")
        tk.Label(card, text="", bg=C["surface"]).pack(pady=4)

        # Teacher selector
        sel = tk.Frame(card, bg=C["surface"])
        sel.pack(fill="x", padx=20, pady=(0, 8))
        tk.Label(sel, text="Select Teacher", font=FONT_SMALL,
                 fg=C["muted"], bg=C["surface"]).pack(anchor="w")
        self._teacher_var = tk.StringVar()
        self._teacher_cb  = ttk.Combobox(sel, textvariable=self._teacher_var,
                                          state="readonly", width=40,
                                          font=FONT_BODY)
        self._teacher_cb.pack(anchor="w", pady=(4,0))
        self._teacher_cb.bind("<<ComboboxSelected>>", self._on_teacher_select)

        # Course selector
        csel = tk.Frame(card, bg=C["surface"])
        csel.pack(fill="x", padx=20, pady=(0, 8))
        tk.Label(csel, text="Course", font=FONT_SMALL,
                 fg=C["muted"], bg=C["surface"]).pack(anchor="w")
        self._course_var = tk.StringVar()
        self._course_cb  = ttk.Combobox(csel, textvariable=self._course_var,
                                         state="readonly", width=30, font=FONT_BODY)
        self._course_cb.pack(anchor="w", pady=(4,0))

        # Ratings
        r_frame = tk.Frame(card, bg=C["surface"])
        r_frame.pack(fill="x", padx=20, pady=(8, 4))
        tk.Label(r_frame, text="Ratings", font=FONT_H3,
                 fg=C["text"], bg=C["surface"]).pack(anchor="w", pady=(0,6))

        self._r_overall   = StarRating(r_frame, label="Overall Rating")
        self._r_teaching  = StarRating(r_frame, label="Teaching Quality")
        self._r_avail     = StarRating(r_frame, label="Availability")
        self._r_content   = StarRating(r_frame, label="Course Content")
        for w in (self._r_overall, self._r_teaching, self._r_avail, self._r_content):
            w.pack(anchor="w", pady=2)

        # Comments
        c_frame = tk.Frame(card, bg=C["surface"])
        c_frame.pack(fill="x", padx=20, pady=(8, 4))
        tk.Label(c_frame, text="Comments (optional)", font=FONT_SMALL,
                 fg=C["muted"], bg=C["surface"]).pack(anchor="w")
        self._comments = tk.Text(c_frame, height=4, width=60,
                                  bg=C["surface2"], fg=C["text"],
                                  insertbackground=C["text"],
                                  relief="flat", font=FONT_BODY,
                                  highlightbackground=C["border"],
                                  highlightthickness=1)
        self._comments.pack(anchor="w", pady=(4,0))

        # Submit
        btn_row = tk.Frame(card, bg=C["surface"])
        btn_row.pack(fill="x", padx=20, pady=16)
        PrimaryBtn(btn_row, "Submit Anonymously 🔒", self._submit).pack(side="left")
        tk.Label(btn_row, text="  Your feedback is encrypted before leaving this app.",
                 font=FONT_SMALL, fg=C["muted"], bg=C["surface"]).pack(side="left")

    def _logout(self):
        """Reset session and return to login"""
        self._session = None
        self._form_card.pack_forget()
        self._auth_card.pack(fill="x", padx=30, pady=(0, 14))
        self._status.set("Logged out. Enter credentials to provide feedback.", "muted")

    def _populate_form(self):
        names = [f"{t['name']}  ({t['department']})" for t in self._teachers]
        self._teacher_cb["values"] = names

    def _on_teacher_select(self, _=None):
        idx = self._teacher_cb.current()
        if idx < 0:
            return
        t = self._teachers[idx]
        # Intersect teacher courses with student enrolled courses
        enrolled = self._session.enrolled_courses if self._session else []
        courses  = [c for c in t["courses"] if c in enrolled] or t["courses"]
        self._course_cb["values"] = courses
        if courses:
            self._course_cb.set(courses[0])

    def _submit(self):
        if not self._session:
            return

        idx = self._teacher_cb.current()
        if idx < 0:
            self._status.set("Please select a teacher.", "danger"); return
        if not self._course_var.get():
            self._status.set("Please select a course.", "danger"); return
        if self._r_overall.get() == 0:
            self._status.set("Please give an overall rating.", "danger"); return

        t = self._teachers[idx]
        feedback = {
            "teacher_id":       t["id"],
            "teacher_name":     t["name"],
            "course":           self._course_var.get(),
            "semester":         f"Spring-2026",
            "overall_rating":   self._r_overall.get(),
            "teaching_quality": self._r_teaching.get(),
            "availability":     self._r_avail.get(),
            "course_content":   self._r_content.get(),
            "comments":         self._comments.get("1.0", "end").strip(),
        }

        self._status.set("Encrypting and submitting", "warn", animate=True)
        threading.Thread(target=self._do_submit, args=(feedback,), daemon=True).start()

    def _do_submit(self, feedback):
        ok, msg = self._session.submit_feedback(feedback)
        if ok:
            self.after(0, lambda: self._on_submit_success(msg))
        else:
            self.after(0, lambda: self._status.set(f"✗  {msg}", "danger"))

    def _on_submit_success(self, msg):
        self._status._anim = False
        self._form_card.pack_forget()

        self._success_card = Card(self)
        self._success_card.pack(fill="x", padx=30, pady=(0, 20))
        tk.Label(self._success_card, text="✓  Feedback Submitted", font=FONT_H2,
                 fg=C["green"], bg=C["surface"]).pack(padx=20, pady=(16,4), anchor="w")
        tk.Label(self._success_card, text=msg, font=FONT_BODY,
                 fg=C["muted"], bg=C["surface"]).pack(padx=20, pady=(0,4), anchor="w")
        tk.Label(self._success_card,
                 text="Your feedback is now permanently recorded on the blockchain.\n"
                      "It cannot be deleted or modified by anyone, including administration.",
                 font=FONT_SMALL, fg=C["muted"], bg=C["surface"]).pack(padx=20, pady=(0,16), anchor="w")

        btn_frame = tk.Frame(self._success_card, bg=C["surface"])
        btn_frame.pack(padx=20, pady=(0,16))
        PrimaryBtn(btn_frame, "Submit Another Response", self._reset_form).pack(side="left")

        self._status.set("✓  Done — thank you for your anonymous feedback.", "green")

    def _reset_form(self):
        """Reset the form to allow another submission."""
        # Hide success card
        if hasattr(self, '_success_card'):
            self._success_card.pack_forget()
        
        # Clear all form fields
        self._teacher_var.set("")
        self._r_overall.value.set(0)
        self._r_teaching.value.set(0)
        self._r_avail.value.set(0)
        self._r_content.value.set(0)
        self._comments.delete("1.0", "end")
        
        # Show form again
        self._form_card.pack(fill="x", padx=30, pady=(0, 14))
        self._status.set("Ready for another submission. Select a teacher.", "warn")


# ══════════════════════════════════════════════════════════════════════════════
#  Admin Dashboard
# ══════════════════════════════════════════════════════════════════════════════

class AdminDashboard(tk.Frame):

    ADMIN_PASSWORD = "dean2026"   # In production, hash this properly

    def __init__(self, parent):
        super().__init__(parent, bg=C["bg"])
        self._authenticated = False
        self._build()

    def _build(self):
        hdr = tk.Frame(self, bg=C["bg"], pady=20)
        hdr.pack(fill="x", padx=30)
        tk.Label(hdr, text="🏛️  Administration Dashboard",
                 font=FONT_H1, fg=C["text"], bg=C["bg"]).pack(anchor="w")
        tk.Label(hdr, text="Dean / HoD access — view aggregated anonymous feedback",
                 font=FONT_SMALL, fg=C["muted"], bg=C["bg"]).pack(anchor="w")

        self._content = tk.Frame(self, bg=C["bg"])
        self._content.pack(fill="both", expand=True, padx=30)

        self._show_login()

    def _show_login(self):
        for w in self._content.winfo_children():
            w.destroy()

        card = Card(self._content)
        card.pack(fill="x", pady=10)

        tk.Label(card, text="Admin Login", font=FONT_H2,
                 fg=C["accent"], bg=C["surface"]).pack(padx=20, pady=(16,4), anchor="w")

        row = tk.Frame(card, bg=C["surface"])
        row.pack(padx=20, pady=(0,16), anchor="w")
        tk.Label(row, text="Password", font=FONT_SMALL,
                 fg=C["muted"], bg=C["surface"]).pack(anchor="w")
        self._pwd_entry = Entry(row, show="●", width=24)
        self._pwd_entry.pack(side="left", pady=(4,0))
        self._pwd_entry.bind("<Return>", lambda e: self._login())
        PrimaryBtn(row, "Login", self._login).pack(side="left", padx=(10,0), pady=(4,0))
        self._login_status = tk.Label(card, text="", font=FONT_SMALL,
                                       fg=C["danger"], bg=C["surface"])
        self._login_status.pack(padx=20, pady=(0,8), anchor="w")

    def _login(self):
        if self._pwd_entry.get() == self.ADMIN_PASSWORD:
            self._authenticated = True
            self._show_dashboard()
        else:
            self._login_status.config(text="✗  Incorrect password.")

    def _show_dashboard(self):
        for w in self._content.winfo_children():
            w.destroy()

        # ── Top stats row ─────────────────────────────────────────────────────
        stats_row = tk.Frame(self._content, bg=C["bg"])
        stats_row.pack(fill="x", pady=(0, 14))

        results = get_aggregated_results()
        teachers = load_teachers()
        ok, chain_msg = verify_chain()

        self._make_stat(stats_row, "Total Feedback", str(get_total_count()), C["accent"])
        self._make_stat(stats_row, "Teachers Reviewed", str(len(results)), C["accent2"])
        self._make_stat(stats_row, "Blockchain", "✓ Intact" if ok else "✗ TAMPERED", C["green"] if ok else C["danger"])

        # ── Controls ──────────────────────────────────────────────────────────
        ctrl = tk.Frame(self._content, bg=C["bg"])
        ctrl.pack(fill="x", pady=(0, 10))
        SecondaryBtn(ctrl, "🚪  Logout", self._show_login).pack(side="left", padx=(0,8))
        SecondaryBtn(ctrl, "⟳  Refresh", self._show_dashboard).pack(side="left", padx=(0,8))
        SecondaryBtn(ctrl, "🔍  Verify Blockchain", self._show_chain_verify).pack(side="left", padx=(0,8))
        SecondaryBtn(ctrl, "📋  All Comments", self._show_all_comments).pack(side="left")

        # ── Teacher cards ─────────────────────────────────────────────────────
        container = tk.Frame(self._content, bg=C["bg"])
        container.pack(fill="both", expand=True)

        canvas = tk.Canvas(container, bg=C["bg"], highlightthickness=0)
        sb = ttk.Scrollbar(container, orient="vertical", command=canvas.yview)
        scroll_frame = tk.Frame(canvas, bg=C["bg"])
        window = canvas.create_window((0, 0), window=scroll_frame, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        _install_scroll_handlers(canvas, scroll_frame, window)

        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        for t in teachers:
            data = results.get(t["id"], {})
            self._make_teacher_card(scroll_frame, t, data)

    def _make_stat(self, parent, label, value, color):
        card = tk.Frame(parent, bg=C["surface"],
                        highlightbackground=C["border"], highlightthickness=1)
        card.pack(side="left", padx=(0,10), ipadx=20, ipady=10)
        tk.Label(card, text=value, font=("Helvetica", 22, "bold"),
                 fg=color, bg=C["surface"]).pack(padx=16, pady=(8,0))
        tk.Label(card, text=label, font=FONT_SMALL,
                 fg=C["muted"], bg=C["surface"]).pack(padx=16, pady=(0,8))

    def _make_teacher_card(self, parent, teacher, data):
        card = Card(parent)
        card.pack(fill="x", pady=(0, 10))

        top = tk.Frame(card, bg=C["surface"])
        top.pack(fill="x", padx=20, pady=(14, 8))

        # Name + dept
        tk.Label(top, text=teacher["name"], font=FONT_H2,
                 fg=C["text"], bg=C["surface"]).pack(side="left")
        tk.Label(top, text=f"  {teacher['department']}  •  " +
                           ", ".join(teacher["courses"]),
                 font=FONT_SMALL, fg=C["muted"], bg=C["surface"]).pack(side="left", padx=(4,0))

        count = data.get("count", 0)
        tk.Label(top, text=f"{count} response{'s' if count != 1 else ''}",
                 font=FONT_SMALL, fg=C["muted"], bg=C["surface"]).pack(side="right")

        if count == 0:
            tk.Label(card, text="No feedback received yet.",
                     font=FONT_SMALL, fg=C["muted"], bg=C["surface"]).pack(padx=20, pady=(0,14), anchor="w")
            return

        # Rating bars
        metrics = [
            ("Overall",          data.get("avg_rating", 0)),
            ("Teaching Quality", data.get("avg_teaching", 0)),
            ("Availability",     data.get("avg_availability", 0)),
            ("Course Content",   data.get("avg_course_content", 0)),
        ]
        bar_frame = tk.Frame(card, bg=C["surface"])
        bar_frame.pack(fill="x", padx=20, pady=(0, 8))

        for label, val in metrics:
            if val == 0:
                continue
            row = tk.Frame(bar_frame, bg=C["surface"])
            row.pack(fill="x", pady=2)
            tk.Label(row, text=label, font=FONT_SMALL, fg=C["muted"],
                     bg=C["surface"], width=18, anchor="w").pack(side="left")

            track = tk.Frame(row, bg=C["surface2"], height=8, width=200)
            track.pack(side="left", padx=(4,0))
            track.pack_propagate(False)

            fill_w = int((val / 5.0) * 200)
            color  = C["green"] if val >= 4 else C["warn"] if val >= 2.5 else C["danger"]
            tk.Frame(track, bg=color, height=8, width=fill_w).place(x=0, y=0)

            stars = "★" * round(val) + "☆" * (5 - round(val))
            tk.Label(row, text=f"{val:.1f}  {stars}", font=FONT_SMALL,
                     fg=C["warn"], bg=C["surface"]).pack(side="left", padx=6)

        # Show latest comment
        comments = data.get("comments", [])
        if comments:
            c_frame = tk.Frame(card, bg=C["surface2"],
                               highlightbackground=C["border"], highlightthickness=1)
            c_frame.pack(fill="x", padx=20, pady=(0,14))
            tk.Label(c_frame, text="Latest comment:",
                     font=FONT_SMALL, fg=C["muted"], bg=C["surface2"]).pack(padx=10, pady=(6,2), anchor="w")
            tk.Label(c_frame, text=f'"{comments[-1]}"',
                     font=FONT_BODY, fg=C["text"], bg=C["surface2"],
                     wraplength=500, justify="left").pack(padx=10, pady=(0,8), anchor="w")

            if len(comments) > 1:
                SecondaryBtn(card, f"View all {len(comments)} comments",
                             lambda tid=teacher["id"]: self._show_teacher_comments(tid)
                             ).pack(padx=20, pady=(0,10), anchor="w")

    def _show_all_comments(self):
        win = tk.Toplevel(self)
        win.title("All Anonymous Comments")
        win.configure(bg=C["bg"])
        win.geometry("700x500")

        tk.Label(win, text="All Anonymous Comments",
                 font=FONT_H2, fg=C["text"], bg=C["bg"]).pack(padx=20, pady=16, anchor="w")

        txt = scrolledtext.ScrolledText(win, bg=C["surface2"], fg=C["text"],
                                         font=FONT_MONO, relief="flat")
        txt.pack(fill="both", expand=True, padx=20, pady=(0,20))

        results = get_aggregated_results()
        teachers = {t["id"]: t["name"] for t in load_teachers()}
        for tid, data in results.items():
            for c in data.get("comments", []):
                txt.insert("end", f"[{teachers.get(tid, tid)}]\n{c}\n\n")
        txt.config(state="disabled")

    def _show_teacher_comments(self, teacher_id):
        win = tk.Toplevel(self)
        win.title("Teacher Feedback Comments")
        win.configure(bg=C["bg"])
        win.geometry("600x400")

        teachers = {t["id"]: t["name"] for t in load_teachers()}
        tk.Label(win, text=teachers.get(teacher_id, teacher_id),
                 font=FONT_H2, fg=C["text"], bg=C["bg"]).pack(padx=20, pady=16, anchor="w")

        txt = scrolledtext.ScrolledText(win, bg=C["surface2"], fg=C["text"],
                                         font=FONT_BODY, relief="flat")
        txt.pack(fill="both", expand=True, padx=20, pady=(0,20))

        feedbacks = get_feedback_for_teacher(teacher_id)
        for i, fb in enumerate(feedbacks, 1):
            c = fb.get("comments", "").strip()
            if c:
                txt.insert("end", f"{i}. {c}\n\n")
        txt.config(state="disabled")

    def _show_chain_verify(self):
        ok, msg = verify_chain()
        color = C["green"] if ok else C["danger"]
        icon  = "✓" if ok else "✗"
        messagebox.showinfo("Blockchain Integrity",
                            f"{icon}  {msg}\n\n"
                            f"Total blocks: {get_total_count()}\n"
                            f"Backup file: feedback_chain_backup.json")


# ══════════════════════════════════════════════════════════════════════════════
#  Main App Window
# ══════════════════════════════════════════════════════════════════════════════

class App(tk.Tk):

    def __init__(self):
        super().__init__()
        self.title("Anonymous Teacher Feedback System")
        self.geometry("700x600")
        self.configure(bg=C["bg"])
        self.resizable(True, True)

        self._style()
        self._build_tabs()

    def _style(self):
        style = ttk.Style(self)
        style.theme_use("clam")

        # Notebook tabs
        style.configure("TNotebook",
                         background=C["bg"], borderwidth=0)
        style.configure("TNotebook.Tab",
                         background=C["surface"], foreground=C["muted"],
                         font=FONT_H3, padding=[20, 10])
        style.map("TNotebook.Tab",
                  background=[("selected", C["surface2"])],
                  foreground=[("selected", C["accent"])])

        # Combobox
        style.configure("TCombobox",
                         fieldbackground=C["surface2"],
                         background=C["surface2"],
                         foreground=C["text"],
                         selectbackground=C["accent"],
                         selectforeground="white")
        self.option_add("*TCombobox*Listbox.background",  C["surface2"])
        self.option_add("*TCombobox*Listbox.foreground",  C["text"])
        self.option_add("*TCombobox*Listbox.selectBackground", C["accent"])

        # Scrollbar
        style.configure("Vertical.TScrollbar",
                         background=C["surface2"], troughcolor=C["bg"],
                         borderwidth=0, arrowsize=12)

    def _build_tabs(self):
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True)

        student_frame  = tk.Frame(nb, bg=C["bg"])
        admin_frame    = tk.Frame(nb, bg=C["bg"])
        teacher_frame  = tk.Frame(nb, bg=C["bg"])
        inbox_frame    = tk.Frame(nb, bg=C["bg"])

        nb.add(student_frame,  text="🎓  Student Portal")
        nb.add(admin_frame,    text="🏛️  Admin Dashboard")
        nb.add(teacher_frame,  text="✉️  Teacher Messaging")
        nb.add(inbox_frame,    text="📬  Student Inbox")

        # Scrollable student portal
        s_canvas = tk.Canvas(student_frame, bg=C["bg"], highlightthickness=0)
        s_sb     = ttk.Scrollbar(student_frame, orient="vertical", command=s_canvas.yview)
        s_inner  = StudentPortal(s_canvas)

        window = s_canvas.create_window((0, 0), window=s_inner, anchor="nw")
        s_canvas.configure(yscrollcommand=s_sb.set)
        _install_scroll_handlers(s_canvas, s_inner, window)
        s_canvas.pack(side="left", fill="both", expand=True)
        s_sb.pack(side="right", fill="y")

        def _on_mw(e):
            s_canvas.yview_scroll(int(-1 * (e.delta / 120)), "units")
        s_canvas.bind_all("<MouseWheel>", _on_mw)

        AdminDashboard(admin_frame).pack(fill="both", expand=True)
        TeacherMessagingPortal(teacher_frame).pack(fill="both", expand=True)
        StudentInboxPortal(inbox_frame).pack(fill="both", expand=True)


# ══════════════════════════════════════════════════════════════════════════════
#  Teacher Messaging Portal
#  Teachers log in with their ID + password, then send encrypted messages
#  to the admin. Messages are RSA-OAEP encrypted before hitting the chain.
# ══════════════════════════════════════════════════════════════════════════════

class TeacherMessagingPortal(tk.Frame):

    def __init__(self, parent):
        super().__init__(parent, bg=C["bg"])
        self._teacher   = None   # dict from teachers.json
        self._build()

    def _build(self):
        hdr = tk.Frame(self, bg=C["bg"], pady=20)
        hdr.pack(fill="x", padx=30)
        tk.Label(hdr, text="✉️  Teacher Messaging Portal",
                 font=FONT_H1, fg=C["text"], bg=C["bg"]).pack(anchor="w")
        tk.Label(hdr, text="Send an encrypted message to the Admin — stored on the messaging blockchain",
                 font=FONT_SMALL, fg=C["muted"], bg=C["bg"]).pack(anchor="w")

        self._content = tk.Frame(self, bg=C["bg"])
        self._content.pack(fill="both", expand=True, padx=30)
        self._status = StatusBar(self)
        self._status.pack(fill="x", padx=30, pady=(0, 10))
        self._show_login()

    # ── Login ─────────────────────────────────────────────────────────────────

    def _show_login(self):
        for w in self._content.winfo_children():
            w.destroy()

        card = Card(self._content)
        card.pack(fill="x", pady=10)
        tk.Label(card, text="Teacher Login", font=FONT_H2,
                 fg=C["accent"], bg=C["surface"]).pack(padx=20, pady=(16,4), anchor="w")

        row = tk.Frame(card, bg=C["surface"])
        row.pack(padx=20, pady=(0,8), anchor="w")
        tk.Label(row, text="Teacher ID  (e.g. T01)", font=FONT_SMALL,
                 fg=C["muted"], bg=C["surface"]).pack(anchor="w")
        self._tid_entry = Entry(row, width=14)
        self._tid_entry.pack(side="left", pady=(4,0))

        row2 = tk.Frame(card, bg=C["surface"])
        row2.pack(padx=20, pady=(0,16), anchor="w")
        tk.Label(row2, text="Password", font=FONT_SMALL,
                 fg=C["muted"], bg=C["surface"]).pack(anchor="w")
        self._tpw_entry = Entry(row2, show="●", width=20)
        self._tpw_entry.pack(side="left", pady=(4,0))
        self._tpw_entry.bind("<Return>", lambda e: self._login())
        PrimaryBtn(row2, "Login", self._login).pack(side="left", padx=(10,0), pady=(4,0))

        self._login_err = tk.Label(card, text="", font=FONT_SMALL,
                                   fg=C["danger"], bg=C["surface"])
        self._login_err.pack(padx=20, pady=(0,8), anchor="w")

    def _login(self):
        tid = self._tid_entry.get().strip().upper()
        pw  = self._tpw_entry.get()
        teachers = load_teachers()
        match = next((t for t in teachers if t["id"] == tid and t["password"] == pw), None)
        if match is None:
            self._login_err.config(text="✗  Incorrect ID or password.")
            return
        self._teacher = match
        # Ensure teacher has an RSA keypair (generates once, saved to disk)
        get_or_create_keypair(tid)
        self._show_compose()

    # ── Compose + Sent ────────────────────────────────────────────────────────

    def _show_compose(self):
        for w in self._content.winfo_children():
            w.destroy()

        t = self._teacher
        # Header bar
        info = Card(self._content)
        info.pack(fill="x", pady=(0,10))
        row = tk.Frame(info, bg=C["surface"])
        row.pack(fill="x", padx=20, pady=10)
        tk.Label(row, text=f"Logged in as  {t['name']}  ({t['id']})",
                 font=FONT_H3, fg=C["green"], bg=C["surface"]).pack(side="left")
        SecondaryBtn(row, "�  Logout", self._show_login).pack(side="right", padx=(8,0))
        SecondaryBtn(row, "📥  View Inbox", self._open_teacher_inbox_window).pack(side="right", padx=(0,6))
        SecondaryBtn(row, "⟳  Refresh Inbox", self._refresh_teacher_inbox).pack(side="right", padx=(0,6))

        # ── Compose card ──────────────────────────────────────────────────────
        compose = Card(self._content)
        compose.pack(fill="x", pady=(0,10))
        tk.Label(compose, text="New Message → Admin",
                 font=FONT_H2, fg=C["accent"], bg=C["surface"]).pack(padx=20, pady=(14,4), anchor="w")

        # Ensure admin has keys so teacher knows encryption is ready
        adm_pub = get_public_key("ADMIN")
        if adm_pub is None:
            get_or_create_keypair("ADMIN")
            adm_pub = get_public_key("ADMIN")

        enc_notice = tk.Frame(compose, bg=C["surface2"],
                              highlightbackground=C["border"], highlightthickness=1)
        enc_notice.pack(fill="x", padx=20, pady=(0,10))
        tk.Label(enc_notice,
                 text="🔐  Message will be RSA-OAEP (2048-bit) encrypted with Admin's public key.\n"
                      "Only the Admin's private key can decrypt it.",
                 font=FONT_SMALL, fg=C["muted"], bg=C["surface2"],
                 justify="left").pack(padx=12, pady=8, anchor="w")

        sub_row = tk.Frame(compose, bg=C["surface"])
        sub_row.pack(fill="x", padx=20, pady=(0,6))
        tk.Label(sub_row, text="Subject", font=FONT_SMALL,
                 fg=C["muted"], bg=C["surface"]).pack(anchor="w")
        self._subj_entry = Entry(sub_row, width=50)
        self._subj_entry.pack(anchor="w", pady=(4,0))

        msg_row = tk.Frame(compose, bg=C["surface"])
        msg_row.pack(fill="x", padx=20, pady=(0,6))
        tk.Label(msg_row, text="Message", font=FONT_SMALL,
                 fg=C["muted"], bg=C["surface"]).pack(anchor="w")
        self._msg_text = tk.Text(msg_row, height=5, width=60,
                                 bg=C["surface2"], fg=C["text"],
                                 insertbackground=C["text"], relief="flat",
                                 font=FONT_BODY,
                                 highlightbackground=C["border"], highlightthickness=1)
        self._msg_text.pack(anchor="w", pady=(4,0))

        btn_row = tk.Frame(compose, bg=C["surface"])
        btn_row.pack(fill="x", padx=20, pady=14)
        PrimaryBtn(btn_row, "🔒  Encrypt & Send to Admin", self._send_msg).pack(side="left")

        # ── Sent messages ──────────────────────────────────────────────────────
        self._refresh_sent()
        self._refresh_teacher_inbox()

    def _refresh_teacher_inbox(self):
        if hasattr(self, "_inbox_card") and self._inbox_card.winfo_exists():
            self._inbox_card.destroy()

        inbox = msg_chain.get_teacher_inbox(self._teacher["id"])
        self._inbox_card = Card(self._content)
        self._inbox_card.pack(fill="x", pady=(0,10))
        tk.Label(self._inbox_card, text=f"Messages from Admin ({len(inbox)})",
                 font=FONT_H2, fg=C["accent2"], bg=C["surface"]).pack(padx=20, pady=(14,6), anchor="w")

        if not inbox:
            tk.Label(self._inbox_card, text="No admin messages yet.",
                     font=FONT_SMALL, fg=C["muted"], bg=C["surface"]).pack(padx=20, pady=(0,14), anchor="w")
            return

        for m in reversed(inbox):
            receipt = Card(self._inbox_card)
            receipt.pack(fill="x", padx=20, pady=(0,8))

            header = tk.Frame(receipt, bg=C["surface2"])
            header.pack(fill="x", padx=12, pady=(10,4))
            tk.Label(header, text="RECEIPT",
                     font=FONT_SMALL, fg=C["accent"], bg=C["surface2"]).pack(side="left")
            tk.Label(header, text=m["timestamp"],
                     font=FONT_SMALL, fg=C["muted"], bg=C["surface2"]).pack(side="left", padx=(8,0))
            SecondaryBtn(header, "View message", lambda m=m: self._show_teacher_message(m)).pack(side="right")

            tk.Label(receipt, text=f"Subject: {m['subject']}", font=FONT_H3,
                     fg=C["text"], bg=C["surface"]).pack(anchor="w", padx=12, pady=(0,4))
            tk.Label(receipt, text=m["message"], font=FONT_BODY,
                     fg=C["text"], bg=C["surface"], wraplength=520, justify="left").pack(
                     anchor="w", padx=12, pady=(0,8))
            tk.Label(receipt, text=f"Block receipt: …{m['block_hash']}",
                     font=FONT_SMALL, fg=C["muted"], bg=C["surface"]).pack(
                     anchor="w", padx=12, pady=(0,10))

    def _show_teacher_message(self, message):
        win = tk.Toplevel(self)
        win.title("Message from Admin")
        win.configure(bg=C["bg"])
        win.geometry("560x380")

        tk.Label(win, text="Admin Message",
                 font=FONT_H2, fg=C["text"], bg=C["bg"]).pack(anchor="w", padx=20, pady=(20,8))
        tk.Label(win, text=f"Subject: {message['subject']}",
                 font=FONT_H3, fg=C["accent2"], bg=C["bg"]).pack(anchor="w", padx=20, pady=(0,10))
        tk.Label(win, text=f"Received: {message['timestamp']}",
                 font=FONT_SMALL, fg=C["muted"], bg=C["bg"]).pack(anchor="w", padx=20)
        tk.Label(win, text=f"Block receipt: …{message['block_hash']}",
                 font=FONT_MONO, fg=C["muted"], bg=C["bg"]).pack(anchor="w", padx=20, pady=(0,10))

        body = scrolledtext.ScrolledText(win, bg=C["surface"], fg=C["text"],
                                        font=FONT_BODY, relief="flat",
                                        insertbackground=C["text"], height=12)
        body.pack(fill="both", expand=True, padx=20, pady=(0,20))
        body.insert("end", message["message"])
        body.config(state="disabled")

    def _open_teacher_inbox_window(self):
        win = tk.Toplevel(self)
        win.title("Teacher Inbox")
        win.configure(bg=C["bg"])
        win.geometry("640x520")

        tk.Label(win, text="Received Messages from Admin",
                 font=FONT_H2, fg=C["text"], bg=C["bg"]).pack(anchor="w", padx=20, pady=(20,6))
        tk.Label(win, text="Open any message to read the full contents.",
                 font=FONT_SMALL, fg=C["muted"], bg=C["bg"]).pack(anchor="w", padx=20, pady=(0,12))

        inbox = msg_chain.get_teacher_inbox(self._teacher["id"])
        if not inbox:
            tk.Label(win, text="No admin messages yet.",
                     font=FONT_SMALL, fg=C["muted"], bg=C["bg"]).pack(anchor="w", padx=20, pady=20)
            return

        container = tk.Frame(win, bg=C["bg"])
        container.pack(fill="both", expand=True, padx=10, pady=(0,10))
        canvas = tk.Canvas(container, bg=C["bg"], highlightthickness=0)
        sb = ttk.Scrollbar(container, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg=C["bg"])
        window = canvas.create_window((0,0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        _install_scroll_handlers(canvas, inner, window)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        for m in reversed(inbox):
            receipt = Card(inner)
            receipt.pack(fill="x", padx=16, pady=(0,10))
            tk.Label(receipt, text=f"{m['timestamp']}",
                     font=FONT_SMALL, fg=C["muted"], bg=C["surface"]).pack(anchor="w", padx=12, pady=(10,0))
            tk.Label(receipt, text=f"Subject: {m['subject']}",
                     font=FONT_H3, fg=C["text"], bg=C["surface"]).pack(anchor="w", padx=12, pady=(4,8))
            tk.Label(receipt, text=m["message"], font=FONT_BODY,
                     fg=C["text"], bg=C["surface"], wraplength=560, justify="left").pack(
                     anchor="w", padx=12, pady=(0,8))
            SecondaryBtn(receipt, "View message", lambda m=m: self._show_teacher_message(m)).pack(anchor="e", padx=12, pady=(0,10))

    def _refresh_sent(self):
        if hasattr(self, "_sent_card") and self._sent_card.winfo_exists():
            self._sent_card.destroy()

        sent = msg_chain.get_teacher_sent(self._teacher["id"])
        self._sent_card = Card(self._content)
        self._sent_card.pack(fill="x", pady=(0,10))
        tk.Label(self._sent_card, text=f"Sent Messages ({len(sent)})",
                 font=FONT_H2, fg=C["accent"], bg=C["surface"]).pack(padx=20, pady=(14,6), anchor="w")

        if not sent:
            tk.Label(self._sent_card, text="No messages sent yet.",
                     font=FONT_SMALL, fg=C["muted"], bg=C["surface"]).pack(padx=20, pady=(0,14), anchor="w")
            return

        for m in reversed(sent):
            row = tk.Frame(self._sent_card, bg=C["surface2"],
                           highlightbackground=C["border"], highlightthickness=1)
            row.pack(fill="x", padx=20, pady=(0,4))
            tk.Label(row, text=m["subject"], font=FONT_H3,
                     fg=C["text"], bg=C["surface2"]).pack(side="left", padx=10, pady=6)
            tk.Label(row, text=m["timestamp"], font=FONT_SMALL,
                     fg=C["muted"], bg=C["surface2"]).pack(side="left", padx=4)
            tk.Label(row, text=f"block …{m['block_hash']}", font=FONT_MONO,
                     fg=C["muted"], bg=C["surface2"]).pack(side="right", padx=10)

        tk.Frame(self._sent_card, bg=C["surface"]).pack(pady=6)

    def _send_msg(self):
        subj = self._subj_entry.get().strip()
        msg  = self._msg_text.get("1.0", "end").strip()
        if not subj:
            self._status.set("Please enter a subject.", "danger"); return
        if not msg:
            self._status.set("Please enter a message.", "danger"); return

        self._status.set("Encrypting with admin RSA public key…", "warn", animate=True)
        threading.Thread(target=self._do_send, args=(subj, msg), daemon=True).start()

    def _do_send(self, subj, msg):
        ok, result = msg_chain.send_teacher_to_admin(
            self._teacher["id"], self._teacher["name"], subj, msg
        )
        if ok:
            self.after(0, lambda: self._on_sent(subj))
        else:
            self.after(0, lambda: self._status.set(f"✗  {result}", "danger"))

    def _on_sent(self, subj):
        self._status._anim = False
        self._status.set(f"✓  Message '{subj}' encrypted and stored on blockchain.", "green")
        self._subj_entry.delete(0, "end")
        self._msg_text.delete("1.0", "end")
        self._refresh_sent()


# ══════════════════════════════════════════════════════════════════════════════
#  Admin Messaging Panel  (inside AdminDashboard — injected via method)
#  Added as a separate scrollable view launched from the dashboard.
# ══════════════════════════════════════════════════════════════════════════════

# We extend AdminDashboard by monkey-patching _show_dashboard to add
# a "📨 Messages" button that opens a toplevel.

_orig_show_dashboard = AdminDashboard._show_dashboard

def _patched_show_dashboard(self):
    _orig_show_dashboard(self)
    # Add messaging button to the ctrl row that already exists
    for child in self._content.winfo_children():
        # Find the ctrl frame (second child = stats, third = ctrl)
        if isinstance(child, tk.Frame):
            for btn in child.winfo_children():
                if isinstance(btn, SecondaryBtn):
                    SecondaryBtn(child, "📨  Messages", self._open_messaging).pack(
                        side="left", padx=(8,0))
                    return

def _admin_open_messaging(self):
    AdminMessagingWindow(self, self.ADMIN_PASSWORD)

AdminDashboard._show_dashboard  = _patched_show_dashboard
AdminDashboard._open_messaging  = _admin_open_messaging


class AdminMessagingWindow(tk.Toplevel):
    """
    Popup window for the Admin:
      Left pane  — Inbox (teacher→admin, decrypted)
      Right pane — Compose (admin→student, RSA encrypted)
    """

    def __init__(self, parent, password):
        super().__init__(parent)
        self.title("Admin Messaging Centre")
        self.configure(bg=C["bg"])
        self.geometry("860x600")
        # Ensure admin keypair exists
        get_or_create_keypair("ADMIN")
        self._build()

    def _build(self):
        tk.Label(self, text="📨  Admin Messaging Centre",
                 font=FONT_H1, fg=C["text"], bg=C["bg"]).pack(anchor="w", padx=20, pady=(16,4))
        tk.Label(self, text="All messages are RSA-OAEP encrypted on the blockchain",
                 font=FONT_SMALL, fg=C["muted"], bg=C["bg"]).pack(anchor="w", padx=20)

        panes = tk.Frame(self, bg=C["bg"])
        panes.pack(fill="both", expand=True, padx=20, pady=14)

        # ── Left: Inbox ───────────────────────────────────────────────────────
        left = tk.Frame(panes, bg=C["bg"])
        left.pack(side="left", fill="both", expand=True, padx=(0,10))

        tk.Label(left, text="Inbox — Teacher Messages",
                 font=FONT_H2, fg=C["accent"], bg=C["bg"]).pack(anchor="w")

        ok, chain_msg = msg_chain.verify()
        tk.Label(left,
                 text=f"{'✓' if ok else '✗'}  Chain: {chain_msg}",
                 font=FONT_SMALL,
                 fg=C["green"] if ok else C["danger"],
                 bg=C["bg"]).pack(anchor="w", pady=(0,6))

        msgs = msg_chain.get_admin_inbox()
        if not msgs:
            tk.Label(left, text="No messages yet.",
                     font=FONT_SMALL, fg=C["muted"], bg=C["bg"]).pack(anchor="w")
        else:
            scroll_frame = tk.Frame(left, bg=C["bg"])
            scroll_frame.pack(fill="both", expand=True)
            canvas = tk.Canvas(scroll_frame, bg=C["bg"], highlightthickness=0)
            sb = ttk.Scrollbar(scroll_frame, orient="vertical", command=canvas.yview)
            inner = tk.Frame(canvas, bg=C["bg"])
            window = canvas.create_window((0,0), window=inner, anchor="nw")
            canvas.configure(yscrollcommand=sb.set)
            _install_scroll_handlers(canvas, inner, window)
            canvas.pack(side="left", fill="both", expand=True)
            sb.pack(side="right", fill="y")

            for m in reversed(msgs):
                card = Card(inner)
                card.pack(fill="x", pady=(0,6))
                tk.Label(card, text=f"From: {m['from_name']}  ({m['from_id']})",
                         font=FONT_H3, fg=C["accent"], bg=C["surface"]).pack(padx=12, pady=(8,2), anchor="w")
                tk.Label(card, text=f"Subject: {m['subject']}",
                         font=FONT_BODY, fg=C["text"], bg=C["surface"]).pack(padx=12, anchor="w")
                tk.Label(card, text=m["message"], font=FONT_BODY,
                         fg=C["text"], bg=C["surface"], wraplength=320, justify="left").pack(
                         padx=12, pady=(4,2), anchor="w")
                tk.Label(card, text=f"{m['timestamp']}  •  block …{m['block_hash']}",
                         font=FONT_SMALL, fg=C["muted"], bg=C["surface"]).pack(
                         padx=12, pady=(0,8), anchor="w")

        # ── Right: Compose to Recipient ─────────────────────────────────────────
        right = tk.Frame(panes, bg=C["bg"], width=340)
        right.pack(side="right", fill="y")
        right.pack_propagate(False)

        tk.Label(right, text="Send Message → Recipient",
                 font=FONT_H2, fg=C["accent2"], bg=C["bg"]).pack(anchor="w")

        tk.Label(right, text="Recipient Type", font=FONT_SMALL,
                 fg=C["muted"], bg=C["bg"]).pack(anchor="w", pady=(10,0))
        self._recipient_type = tk.StringVar(value="Student")
        self._recipient_type_cb = ttk.Combobox(
            right, textvariable=self._recipient_type,
            values=["Student", "Teacher"], state="readonly",
            width=18, font=FONT_BODY)
        self._recipient_type_cb.pack(anchor="w", pady=(4,0))
        self._recipient_type_cb.bind("<<ComboboxSelected>>", self._update_recipient_hint)

        tk.Label(right, text="Recipient ID", font=FONT_SMALL,
                 fg=C["muted"], bg=C["bg"]).pack(anchor="w", pady=(10,0))
        self._to_id_entry = Entry(right, width=26)
        self._to_id_entry.pack(anchor="w", pady=(4,0))

        self._recipient_hint = tk.Label(right,
                                        text="Enter student roll number or teacher ID.",
                                        font=FONT_SMALL, fg=C["muted"], bg=C["bg"])
        self._recipient_hint.pack(anchor="w", pady=(4,0))

        tk.Label(right, text="Subject", font=FONT_SMALL,
                 fg=C["muted"], bg=C["bg"]).pack(anchor="w", pady=(10,0))
        self._subj_entry = Entry(right, width=36)
        self._subj_entry.pack(anchor="w", pady=(4,0))

        tk.Label(right, text="Message", font=FONT_SMALL,
                 fg=C["muted"], bg=C["bg"]).pack(anchor="w", pady=(10,0))
        self._msg_text = tk.Text(right, height=7, width=38,
                                 bg=C["surface2"], fg=C["text"],
                                 insertbackground=C["text"], relief="flat",
                                 font=FONT_BODY,
                                 highlightbackground=C["border"], highlightthickness=1)
        self._msg_text.pack(anchor="w", pady=(4,0))

        enc_lbl = tk.Label(right,
                           text="🔐  Encrypted with recipient's RSA public key",
                           font=FONT_SMALL, fg=C["muted"], bg=C["bg"])
        enc_lbl.pack(anchor="w", pady=(6,0))

        self._send_status = tk.Label(right, text="", font=FONT_SMALL,
                                     fg=C["green"], bg=C["bg"])
        self._send_status.pack(anchor="w")

        PrimaryBtn(right, "🔒  Encrypt & Send", self._send_message).pack(
            anchor="w", pady=10)

    def _update_recipient_hint(self, _=None):
        if self._recipient_type.get() == "Teacher":
            self._recipient_hint.config(text="Enter a teacher ID like T01.")
        else:
            self._recipient_hint.config(text="Enter a student roll number like FA21-BCE-001.")

    def _send_message(self):
        recipient = self._to_id_entry.get().strip()
        subj      = self._subj_entry.get().strip()
        msg       = self._msg_text.get("1.0", "end").strip()
        if not recipient or not subj or not msg:
            self._send_status.config(text="Fill all fields.", fg=C["danger"]); return
        self._send_status.config(text="Encrypting…", fg=C["warn"])
        self.update_idletasks()
        threading.Thread(target=self._do_send, args=(recipient, subj, msg), daemon=True).start()

    def _do_send(self, recipient, subj, msg):
        if self._recipient_type.get() == "Teacher":
            ok, result = msg_chain.send_admin_to_teacher(recipient.upper(), subj, msg)
        else:
            ok, result = msg_chain.send_admin_to_student(recipient, subj, msg)
        color = C["green"] if ok else C["danger"]
        icon  = "✓" if ok else "✗"
        self.after(0, lambda: self._send_status.config(
            text=f"{icon}  {result}", fg=color))
        if ok:
            self.after(0, lambda: (
                self._to_id_entry.delete(0, "end"),
                self._subj_entry.delete(0, "end"),
                self._msg_text.delete("1.0", "end"),
            ))


# ══════════════════════════════════════════════════════════════════════════════
#  Student Inbox Portal
#  Student enters roll number → generates RSA keypair (once) → reads
#  admin messages decrypted with their private key.
# ══════════════════════════════════════════════════════════════════════════════

class StudentInboxPortal(tk.Frame):

    def __init__(self, parent):
        super().__init__(parent, bg=C["bg"])
        self._roll = None
        self._build()

    def _build(self):
        hdr = tk.Frame(self, bg=C["bg"], pady=20)
        hdr.pack(fill="x", padx=30)
        tk.Label(hdr, text="📬  Student Inbox",
                 font=FONT_H1, fg=C["text"], bg=C["bg"]).pack(anchor="w")
        tk.Label(hdr,
                 text="Messages from Admin — decrypted locally with your private RSA key",
                 font=FONT_SMALL, fg=C["muted"], bg=C["bg"]).pack(anchor="w")

        self._content = tk.Frame(self, bg=C["bg"])
        self._content.pack(fill="both", expand=True, padx=30)
        self._status = StatusBar(self)
        self._status.pack(fill="x", padx=30, pady=(0,10))
        self._show_login()

    def _show_login(self):
        for w in self._content.winfo_children():
            w.destroy()

        card = Card(self._content)
        card.pack(fill="x", pady=10)
        tk.Label(card, text="Enter your Roll Number & Password to access messages",
                 font=FONT_H2, fg=C["accent"], bg=C["surface"]).pack(padx=20, pady=(16,4), anchor="w")

        row = tk.Frame(card, bg=C["surface"])
        row.pack(padx=20, pady=(0,8), anchor="w")
        tk.Label(row, text="Roll Number", font=FONT_SMALL,
                 fg=C["muted"], bg=C["surface"]).pack(anchor="w")
        self._roll_entry = Entry(row, width=26)
        self._roll_entry.pack(side="left", pady=(4,0))
        self._roll_entry.bind("<Return>", lambda e: self._open_inbox())

        row2 = tk.Frame(card, bg=C["surface"])
        row2.pack(padx=20, pady=(0,16), anchor="w")
        tk.Label(row2, text="Password (1234)", font=FONT_SMALL,
                 fg=C["muted"], bg=C["surface"]).pack(anchor="w")
        self._pwd_entry = Entry(row2, show="●", width=20)
        self._pwd_entry.pack(side="left", pady=(4,0))
        self._pwd_entry.bind("<Return>", lambda e: self._open_inbox())
        PrimaryBtn(row2, "Open Inbox", self._open_inbox).pack(side="left", padx=(10,0), pady=(4,0))

        note = tk.Frame(card, bg=C["surface2"],
                        highlightbackground=C["border"], highlightthickness=1)
        note.pack(fill="x", padx=20, pady=(0,16))
        tk.Label(note,
                 text="🔑  Opening your inbox generates a 2048-bit RSA keypair (once).\n"
                      "Your public key is registered so Admin can send you encrypted messages.\n"
                      "Your private key never leaves this device.",
                 font=FONT_SMALL, fg=C["muted"], bg=C["surface2"],
                 justify="left").pack(padx=12, pady=8, anchor="w")

    def _open_inbox(self):
        roll = self._roll_entry.get().strip()
        pwd = self._pwd_entry.get()
        if not roll:
            self._status.set("Enter your roll number.", "danger"); return
        if pwd != "1234":
            self._status.set("Incorrect password.", "danger"); return
        self._status.set("Generating / loading RSA keypair…", "warn", animate=True)
        threading.Thread(target=self._do_open, args=(roll,), daemon=True).start()

    def _do_open(self, roll):
        kp = get_or_create_keypair(roll)   # idempotent
        self._roll = roll
        self.after(0, self._show_inbox)

    def _show_inbox(self):
        self._status._anim = False
        self._status.set(f"✓  RSA keypair ready for {self._roll}. Public key registered.", "green")
        for w in self._content.winfo_children():
            w.destroy()

        # Identity bar
        info = Card(self._content)
        info.pack(fill="x", pady=(0,10))
        row = tk.Frame(info, bg=C["surface"])
        row.pack(fill="x", padx=20, pady=10)
        tk.Label(row, text=f"Inbox — {self._roll}",
                 font=FONT_H2, fg=C["green"], bg=C["surface"]).pack(side="left")
        SecondaryBtn(row, "🚪  Logout", self._show_login).pack(side="right")
        SecondaryBtn(row, "⟳  Refresh", self._show_inbox).pack(side="right", padx=(0,6))
        SecondaryBtn(row, "🔑  Show Public Key", self._show_pubkey).pack(side="right", padx=(0,6))

        # Chain integrity
        ok, chain_msg = msg_chain.verify()
        tk.Label(info, text=f"{'✓' if ok else '✗'}  {chain_msg}",
                 font=FONT_SMALL,
                 fg=C["green"] if ok else C["danger"],
                 bg=C["surface"]).pack(padx=20, pady=(0,10), anchor="w")

        # Messages
        msgs = msg_chain.get_student_inbox(self._roll)

        scroll_outer = tk.Frame(self._content, bg=C["bg"])
        scroll_outer.pack(fill="both", expand=True)
        canvas = tk.Canvas(scroll_outer, bg=C["bg"], highlightthickness=0)
        sb = ttk.Scrollbar(scroll_outer, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg=C["bg"])
        window = canvas.create_window((0,0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        _install_scroll_handlers(canvas, inner, window)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        if not msgs:
            tk.Label(inner, text="No messages from Admin yet.",
                     font=FONT_SMALL, fg=C["muted"], bg=C["bg"]).pack(anchor="w", pady=20)
        else:
            for m in reversed(msgs):
                card = Card(inner)
                card.pack(fill="x", pady=(0,8))

                hdr_row = tk.Frame(card, bg=C["surface"])
                hdr_row.pack(fill="x", padx=16, pady=(10,4))
                tk.Label(hdr_row, text=f"From Admin",
                         font=FONT_H3, fg=C["accent"], bg=C["surface"]).pack(side="left")
                tk.Label(hdr_row, text=m["timestamp"],
                         font=FONT_SMALL, fg=C["muted"], bg=C["surface"]).pack(side="right")

                tk.Label(card, text=f"Subject: {m['subject']}",
                         font=FONT_H3, fg=C["text"], bg=C["surface"]).pack(
                         padx=16, anchor="w")

                body_frame = tk.Frame(card, bg=C["surface2"],
                                      highlightbackground=C["border"], highlightthickness=1)
                body_frame.pack(fill="x", padx=16, pady=(6,4))
                tk.Label(body_frame, text=m["message"],
                         font=FONT_BODY, fg=C["text"], bg=C["surface2"],
                         wraplength=580, justify="left").pack(padx=12, pady=8, anchor="w")

                tk.Label(card, text=f"Block hash prefix: …{m['block_hash']}",
                         font=FONT_MONO, fg=C["muted"], bg=C["surface"]).pack(
                         padx=16, pady=(0,10), anchor="w")

    def _show_pubkey(self):
        pub = get_public_key(self._roll)
        if pub is None:
            return
        win = tk.Toplevel(self)
        win.title("Your RSA Public Key")
        win.configure(bg=C["bg"])
        win.geometry("520x360")
        tk.Label(win, text="Your RSA-2048 Public Key",
                 font=FONT_H2, fg=C["text"], bg=C["bg"]).pack(padx=20, pady=12, anchor="w")
        tk.Label(win,
                 text="Share this with Admin so they can send you encrypted messages.",
                 font=FONT_SMALL, fg=C["muted"], bg=C["bg"]).pack(padx=20, anchor="w")
        txt = scrolledtext.ScrolledText(win, bg=C["surface2"], fg=C["text"],
                                        font=FONT_MONO, relief="flat")
        txt.pack(fill="both", expand=True, padx=20, pady=12)
        txt.insert("end", pub)
        txt.config(state="disabled")


if __name__ == "__main__":
    app = App()
    app.mainloop()
