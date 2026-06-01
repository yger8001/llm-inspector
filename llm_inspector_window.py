#!/usr/bin/env python3
"""LLM Inspector — native always-on-top tkinter window with glow pin button."""
import json
from pathlib import Path
import tkinter as tk

ROOT = Path(__file__).resolve().parent
DATA_FILE = ROOT / "llm_inspector_data.json"
CONFIG_FILE = ROOT / "inspector_config.json"
TASK_FILE = ROOT / "task_progress.json"
STATE_FILE = ROOT / ".inspector_state.json"


def _fmt(n):
    if n >= 1e6: return f"{n/1e6:.1f}M"
    if n >= 1e3: return f"{n/1e3:.1f}K"
    return str(n)


class LLMInspector:
    def __init__(self):
        self.win = tk.Tk()
        self.win.title("LLM Inspector")
        self.win.overrideredirect(True)
        self.win.attributes('-topmost', True)
        self.win.configure(bg='#1e1e1e')
        sw = self.win.winfo_screenwidth()
        self.win.geometry(f"820x36+{(sw-820)//2}+28")
        self.win.wm_attributes('-transparentcolor', '#1e1e1e')

        # ── Pin state ──
        self.pinned = self._load_state()
        self._glow_phase = 0
        self._glow_after_id = None

        # ── Main bar frame ──
        self.bar = tk.Frame(self.win, bg='#252525')
        self.bar.pack(fill='both', expand=True)

        # ── Glow outline (thin border frame around entire bar when pinned) ──
        self.glow_frame = tk.Frame(self.win, bg='#ffd700')
        # Not packed initially - only shown when pinned

        # ── Build bar UI inside self.bar ──
        self._build_ui()

        # ── Apply initial pin state ──
        if self.pinned:
            self._activate_glow()
        self._update_pin_btn()

        # ── Drag ──
        self._setup_drag()

        # ── Right-click menu ──
        self.menu = tk.Menu(self.win, tearoff=0)
        self.menu.add_command(label="Close", command=self.win.destroy)
        self.win.bind('<Button-3>', lambda e: self.menu.post(e.x_root, e.y_root))

        self._refresh()
        self.win.mainloop()

    # ─── Build ────────────────────────────────────────────
    def _build_ui(self):
        f = self.bar
        self._sep = lambda: tk.Label(f, text='', bg='#3c3c3c', width=1).pack(side='left', padx=4, fill='y')

        # Status dot
        self.dot = tk.Label(f, text=' ● ', bg='#252525', fg='#f44747', font=('Segoe UI', 7))
        self.dot.pack(side='left', padx=(8, 0))

        self._sep()
        self.l_in = self._val('--', '#569cd6'); self._unit('in')
        self.l_out = self._val('--', '#dcdcaa'); self._unit('out')
        self.l_tot = self._val('--', '#4ec9b0'); self._unit('tot')
        self._sep()
        self.l_tps = self._val('--', '#ce9178'); self._unit('tok/s')
        self._sep()
        self.l_cost = self._val('0', '#f44747'); self._unit('$')

        # Progress bar
        self.pg_frame = tk.Frame(f, bg='#252525')
        self.pg_name = tk.Label(self.pg_frame, text='', bg='#252525', fg='#888', font=('Segoe UI', 8))
        self.pg_name.pack(side='left', padx=(4, 2))
        self.pg_canvas = tk.Canvas(self.pg_frame, width=120, height=6, bg='#3c3c3c', bd=0, highlightthickness=0)
        self.pg_canvas.pack(side='left', padx=2)
        self.pg_text = tk.Label(self.pg_frame, text='', bg='#252525', fg='#e0e0e0', font=('Segoe UI', 8))
        self.pg_text.pack(side='left', padx=2)

        # Spacer
        tk.Label(f, text='', bg='#252525').pack(side='left', fill='x', expand=True, padx=4)

        # ── Pin button container (for glow outline) ──
        self.pin_container = tk.Frame(f, bg='#252525', bd=0, highlightthickness=0)
        self.pin_container.pack(side='left', padx=(0, 4))

        # Canvas for glow effect behind button
        self.pin_canvas = tk.Canvas(self.pin_container, width=32, height=30,
                                     bg='#252525', bd=0, highlightthickness=0)
        self.pin_canvas.pack()
        self._glow_rect = self.pin_canvas.create_rectangle(2, 2, 30, 28,
                                                            fill='', outline='', width=0)

        # Pin button (emoji inside canvas)
        self._pin_text_id = self.pin_canvas.create_text(
            16, 15, text='\U0001F4CC', font=('Segoe UI', 13), fill='#888', anchor='center'
        )
        self.pin_canvas.bind('<Button-1>', self._toggle_pin)
        self.pin_canvas.bind('<Enter>', self._on_pin_enter)
        self.pin_canvas.bind('<Leave>', self._on_pin_leave)

        # Model name
        self.l_model = tk.Label(f, text='--', bg='#252525', fg='#888', font=('Segoe UI', 8), padx=6)
        self.l_model.pack(side='left')

        # Close button — far right, red square
        self.close_btn = tk.Label(f, text=' ✕ ', bg='#a03030', fg='#fff',
                                   font=('Segoe UI', 10, 'bold'), cursor='hand2', padx=6)
        self.close_btn.pack(side='right')
        self.close_btn.bind('<Button-1>', lambda e: self.win.destroy())
        self.close_btn.bind('<Enter>', lambda e: self.close_btn.configure(bg='#d04444'))
        self.close_btn.bind('<Leave>', lambda e: self.close_btn.configure(bg='#a03030'))

    def _val(self, text, color):
        l = tk.Label(self.bar, text=text, bg='#252525', fg=color, font=('Segoe UI', 9, 'bold'), padx=2)
        l.pack(side='left')
        return l

    def _unit(self, text):
        tk.Label(self.bar, text=text, bg='#252525', fg='#888', font=('Segoe UI', 7), padx=0).pack(side='left')

    # ─── Drag ─────────────────────────────────────────────
    def _setup_drag(self):
        self.bar.bind('<Button-1>', self._drag_start)
        self.bar.bind('<B1-Motion>', self._drag_move)
        for w in (self.dot, self.l_in, self.l_out, self.l_tot, self.l_tps, self.l_cost,
                   self.pg_name, self.pg_text, self.l_model):
            w.bind('<Button-1>', self._drag_start)
            w.bind('<B1-Motion>', self._drag_move)

    def _drag_start(self, event):
        self._dx = event.x
        self._dy = event.y

    def _drag_move(self, event):
        self.win.geometry(f"+{self.win.winfo_x() + event.x - self._dx}+{self.win.winfo_y() + event.y - self._dy}")

    # ─── Pin / Glow ───────────────────────────────────────
    def _load_state(self):
        try:
            if STATE_FILE.exists():
                return json.loads(STATE_FILE.read_text()).get('pinned', False)
        except Exception:
            pass
        return False

    def _save_state(self):
        try:
            STATE_FILE.write_text(json.dumps({'pinned': self.pinned}))
        except Exception:
            pass

    def _toggle_pin(self, event=None):
        self.pinned = not self.pinned
        self.win.attributes('-topmost', self.pinned)
        self._save_state()
        self._update_pin_btn()
        if self.pinned:
            self._activate_glow()
        else:
            self._deactivate_glow()

    def _update_pin_btn(self):
        """Static button style."""
        if self.pinned:
            self.pin_container.configure(bg='#252525')
            self.pin_canvas.configure(bg='#252525')
        else:
            self.pin_container.configure(bg='#252525')
            self.pin_canvas.configure(bg='#252525')

    def _on_pin_enter(self, event):
        self.pin_canvas.itemconfig(self._pin_text_id, fill='#fff')
        self.pin_canvas.configure(bg='#3c3c3c')

    def _on_pin_leave(self, event):
        if not self.pinned:
            self.pin_canvas.itemconfig(self._pin_text_id, fill='#888')
            self.pin_canvas.configure(bg='#252525')
        else:
            self.pin_canvas.itemconfig(self._pin_text_id, fill='#ffd700')

    def _activate_glow(self):
        """Start pulsing glow animation on pin button."""
        self.pin_canvas.itemconfig(self._pin_text_id, fill='#ffd700')
        self._glow_phase = 0
        self._pulse_glow()

    def _deactivate_glow(self):
        """Stop glow, return to normal."""
        if self._glow_after_id:
            self.win.after_cancel(self._glow_after_id)
            self._glow_after_id = None
        self.pin_canvas.itemconfig(self._pin_text_id, fill='#888')
        self.pin_canvas.itemconfig(self._glow_rect, fill='', outline='', width=0)

    def _pulse_glow(self):
        """Animate glow outline with sine-wave opacity, then apply glow to bar border."""
        import math
        self._glow_phase = (self._glow_phase + 0.08) % (2 * math.pi)
        intensity = (math.sin(self._glow_phase) + 1) / 2  # 0..1

        # Glow around the pin button canvas
        r, g, b = 0xff, 0xd7, 0x00  # gold
        r2 = int(0x2a + (0x55 - 0x2a) * intensity)  # bg shimmer
        g2 = int(0x2a + (0x55 - 0x2a) * intensity)

        # Draw glowing outline rect
        alpha_hex = int(0x30 + 0x60 * intensity)  # 0x30..0x90
        color = f'#{r:02x}{g:02x}{b:02x}'
        self.pin_canvas.itemconfig(self._glow_rect, fill='',
                                    outline=color,
                                    width=max(1, int(1 + intensity * 1.5)))

        # Also tint the bar border slightly golden when pinned
        tint = int(0x30 + 0x30 * intensity)
        bar_color = f'#{min(0x3c + tint, 0xff):02x}{min(0x3c + tint//2, 0xff):02x}{0x3c:02x}'
        self.bar.configure(highlightbackground=bar_color, highlightcolor=bar_color,
                          highlightthickness=1)

        if self.pinned:
            self._glow_after_id = self.win.after(40, self._pulse_glow)

    # ─── Data refresh ─────────────────────────────────────
    def _load_config(self):
        try:
            if CONFIG_FILE.exists():
                return json.loads(CONFIG_FILE.read_text(encoding='utf-8'))
        except Exception:
            pass
        return {}

    def _refresh(self):
        try:
            if DATA_FILE.exists():
                d = json.loads(DATA_FILE.read_text(encoding='utf-8'))
                self.l_in.configure(text=_fmt(d.get('total_input', 0)))
                self.l_out.configure(text=_fmt(d.get('total_output', 0)))
                self.l_tot.configure(text=_fmt(d.get('total_tokens', 0)))
                self.l_tps.configure(text=str(d.get('avg_tps', '--')))
                self.l_model.configure(text=d.get('model', '--'))
                self.dot.configure(fg='#f44747' if d.get('error') else '#4ec9b0')

                config = self._load_config()
                pricing = config.get('pricing', {}).get(d.get('model', ''),
                            config.get('pricing', {}).get('default', {}))
                cost = (d.get('total_input', 0)) / 1e6 * (pricing.get('input', 0)) + \
                       (d.get('total_output', 0)) / 1e6 * (pricing.get('output', 0))
                self.l_cost.configure(text=f"{cost:.2f}" if cost > 0 else "0")

            if TASK_FILE.exists():
                tp = json.loads(TASK_FILE.read_text(encoding='utf-8'))
                pct = int(100 * tp.get('current', tp.get('done', 0)) / max(1, tp.get('total', 1)))
                self.pg_name.configure(text=tp.get('name', ''))
                self.pg_canvas.delete('all')
                self.pg_canvas.create_rectangle(0, 0, 120 * pct / 100, 6, fill='#0e639c', width=0)
                self.pg_text.configure(text=f"{pct}%")
                self.pg_frame.pack(side='left', fill='x', expand=True, padx=4)
            else:
                self.pg_frame.pack_forget()
        except Exception:
            pass

        self.win.after(3000, self._refresh)


if __name__ == '__main__':
    LLMInspector()
