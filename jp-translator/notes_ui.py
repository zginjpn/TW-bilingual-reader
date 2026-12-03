"""図版ノートのタブ（画像 + 赤/青ペン + 消しゴム）。"""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

import config
import theme
from a4sheet import A4Sheet
from notes import NoteModel

FONT_UI = theme.FONT_UI


class NotesTab(tk.Frame):
    def __init__(self, parent, model: NoteModel, on_status=None):
        super().__init__(parent, bg=theme.BG)
        self.model = model
        self.on_status = on_status or (lambda _msg: None)
        self.tool = "red"
        self.pen_width = 4.0
        self.include_var = tk.BooleanVar(value=config.pdf_include_notes())
        self._photo = None
        self._scale = 1.0
        self._ox = self._oy = 0.0
        self._last = None

        bar1 = tk.Frame(self, bg=theme.BG)
        bar1.pack(fill="x", padx=4, pady=(4, 2))
        theme.FlatButton(bar1, text="画像を読み込む", command=self.load_image,
                         variant="secondary", padx=8, pady=3,
                         font=(FONT_UI, 8)).pack(side="left", padx=2)
        theme.FlatButton(bar1, text="画像を外す", command=self.remove_image,
                         variant="ghost", padx=8, pady=3,
                         font=(FONT_UI, 8)).pack(side="left", padx=2)
        tk.Frame(bar1, bg=theme.LINE, width=1, height=20).pack(side="left", padx=6, pady=2)
        self.red_btn = tk.Button(bar1, text="赤ペン", relief="flat", bd=0, highlightthickness=0,
                                 padx=9, pady=3, font=(FONT_UI, 8), cursor="hand2",
                                 command=lambda: self.set_tool("red"))
        self.red_btn.pack(side="left", padx=2)
        self.blue_btn = tk.Button(bar1, text="青ペン", relief="flat", bd=0, highlightthickness=0,
                                  padx=9, pady=3, font=(FONT_UI, 8), cursor="hand2",
                                  command=lambda: self.set_tool("blue"))
        self.blue_btn.pack(side="left", padx=2)
        self.eraser_btn = tk.Button(bar1, text="消しゴム", relief="flat", bd=0, highlightthickness=0,
                                    padx=9, pady=3, font=(FONT_UI, 8), cursor="hand2",
                                    command=lambda: self.set_tool("eraser"))
        self.eraser_btn.pack(side="left", padx=2)
        tk.Label(bar1, text="太さ", bg=theme.BG, fg=theme.MUTED,
                 font=(FONT_UI, 8)).pack(side="left", padx=(8, 2))
        self.width_var = tk.DoubleVar(value=4.0)
        ttk.Scale(bar1, from_=1, to=14, variable=self.width_var, length=80,
                  command=lambda _v: setattr(self, "pen_width", float(self.width_var.get()))
                  ).pack(side="left")

        bar2 = tk.Frame(self, bg=theme.BG)
        bar2.pack(fill="x", padx=4, pady=(0, 4))
        theme.FlatButton(bar2, text="元に戻す", command=self.undo, variant="ghost",
                         padx=8, pady=3, font=(FONT_UI, 8)).pack(side="left", padx=2)
        theme.FlatButton(bar2, text="全消去", command=self.clear_strokes, variant="danger",
                         padx=8, pady=3, font=(FONT_UI, 8)).pack(side="left", padx=2)
        theme.FlatButton(bar2, text="PNG 保存", command=self.save_png, variant="secondary",
                         padx=8, pady=3, font=(FONT_UI, 8)).pack(side="left", padx=2)
        tk.Checkbutton(bar2, text="PDF に含める", variable=self.include_var,
                       bg=theme.BG, fg=theme.INK_SOFT, activebackground=theme.BG,
                       selectcolor=theme.ACCENT_L, relief="flat", bd=0,
                       highlightthickness=0, font=(FONT_UI, 8)).pack(side="right", padx=4)
        tk.Label(bar2, text="画像の上に手書きできます", bg=theme.BG, fg=theme.MUTED,
                 font=(FONT_UI, 8)).pack(side="right", padx=6)

        self.sheet = A4Sheet(self, callback=self._on_sheet, padding=False, bg=theme.CARD)
        self.sheet.pack(fill="both", expand=True, pady=(2, 4))
        self.canvas = tk.Canvas(self.sheet.sheet, bg=theme.CARD, highlightthickness=0,
                                cursor="crosshair")
        self.canvas.place(x=0, y=0, relwidth=1, relheight=1)
        self.canvas.bind("<Configure>", lambda e: self.redraw())
        self.canvas.bind("<Button-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.set_tool("red")
        self._redraw_job = self.after(100, self.redraw)
        self.bind("<Destroy>", self._on_destroy, add="+")

    def _on_destroy(self, event):
        if event.widget is self and getattr(self, "_redraw_job", None):
            try:
                self.after_cancel(self._redraw_job)
            except tk.TclError:
                pass
            self._redraw_job = None

    def set_tool(self, tool):
        self.tool = tool
        styles = {
            "red": ("#c0392b", "white", "#fdecea", "#b42318"),
            "blue": ("#1d4ed8", "white", "#e8eefc", "#1d4ed8"),
            "eraser": (theme.INK, "white", theme.CARD_ALT, theme.INK_SOFT),
        }
        for btn, name in ((self.red_btn, "red"), (self.blue_btn, "blue"),
                          (self.eraser_btn, "eraser")):
            on_bg, on_fg, off_bg, off_fg = styles[name]
            if tool == name:
                btn.configure(bg=on_bg, fg=on_fg, activebackground=on_bg, activeforeground=on_fg)
            else:
                btn.configure(bg=off_bg, fg=off_fg, activebackground=off_bg, activeforeground=off_fg)
        self.canvas.configure(cursor="dotbox" if tool == "eraser" else "pencil")

    def _on_sheet(self, scale):
        self._scale = scale
        self.redraw()

    def _to_model(self, x, y):
        w = self.canvas.winfo_width()
        h = self.canvas.winfo_height()
        scale = min(w / config.A4_W, h / config.A4_H) if w > 1 and h > 1 else 1.0
        ox = (w - config.A4_W * scale) / 2
        oy = (h - config.A4_H * scale) / 2
        return (x - ox) / scale, (y - oy) / scale

    def _on_press(self, event):
        mx, my = self._to_model(event.x, event.y)
        self._last = (mx, my)
        if self.tool == "eraser":
            self.model._snapshot()
            self.model.erase(mx, my, 14 / max(self._scale, 0.2), snapshot=False)
        else:
            color = "#d62828" if self.tool == "red" else "#1d4ed8"
            self.model.start_stroke(mx, my, color, self.pen_width)
        self.redraw()

    def _on_drag(self, event):
        mx, my = self._to_model(event.x, event.y)
        if self.tool == "eraser":
            self.model.erase(mx, my, 14 / max(self._scale, 0.2), snapshot=False)
        else:
            self.model.add_point(mx, my)
        self.redraw()

    def _on_release(self, _event):
        if self.tool != "eraser":
            self.model.end_stroke()
        self._last = None
        self.redraw()

    def redraw(self):
        self.canvas.delete("all")
        w = max(1, self.canvas.winfo_width())
        h = max(1, self.canvas.winfo_height())
        scale = min(w / config.A4_W, h / config.A4_H)
        ox = (w - config.A4_W * scale) / 2
        oy = (h - config.A4_H * scale) / 2
        self._scale, self._ox, self._oy = scale, ox, oy
        img = self.model.image_pil()
        if img is not None:
            ix, iy, iw, ih = self.model.image_rect
            disp_w = max(1, int(iw * scale))
            disp_h = max(1, int(ih * scale))
            try:
                resample = getattr(Image, "Resampling", Image).LANCZOS
                im2 = img.resize((disp_w, disp_h), resample)
                self._photo = ImageTk.PhotoImage(im2)
                self.canvas.create_image(ox + ix * scale, oy + iy * scale,
                                         anchor="nw", image=self._photo)
            except Exception:
                self._photo = None
        for stroke in self.model.strokes:
            if not stroke.points:
                continue
            pts = []
            for px, py in stroke.points:
                pts.extend((ox + px * scale, oy + py * scale))
            width = max(1, int(round(stroke.width * scale)))
            if len(pts) == 2:
                x, y = pts
                r = width / 2
                self.canvas.create_oval(x - r, y - r, x + r, y + r, fill=stroke.color, outline="")
            else:
                self.canvas.create_line(*pts, fill=stroke.color, width=width,
                                        capstyle="round", joinstyle="round", smooth=True)

    def load_image(self):
        path = filedialog.askopenfilename(
            parent=self, title="図版・写真を選択",
            filetypes=[("画像", "*.png *.jpg *.jpeg *.webp *.bmp"), ("すべて", "*.*")],
        )
        if not path:
            return
        try:
            self.model.load_image(path)
        except Exception as e:
            messagebox.showerror("図版ノート", f"画像を読み込めません：{e}", parent=self)
            return
        self.redraw()
        self.on_status(f"画像を読み込みました：{os.path.basename(path)}")

    def remove_image(self):
        if not self.model.image_path:
            return
        self.model._snapshot()
        self.model.image_path = ""
        self.model._pil = None
        self.model.image_rect = (0.0, 0.0, config.A4_W, config.A4_H)
        self.redraw()

    def undo(self):
        if self.model.undo():
            self.redraw()
        else:
            self.on_status("元に戻す操作はありません")

    def clear_strokes(self):
        if not self.model.strokes:
            return
        if not messagebox.askyesno("図版ノート", "手書きを全部消しますか？（画像は残ります）", parent=self):
            return
        self.model.clear_strokes()
        self.redraw()

    def save_png(self):
        if not self.model.has_content():
            messagebox.showinfo("図版ノート", "保存する内容がありません。", parent=self)
            return
        path = filedialog.asksaveasfilename(
            parent=self, title="ノートを PNG 保存", defaultextension=".png",
            initialfile="図版ノート.png", filetypes=[("PNG", "*.png")],
        )
        if not path:
            return
        try:
            self.model.render_png(path, width=1240)
        except Exception as e:
            messagebox.showerror("図版ノート", f"保存できません：{e}", parent=self)
            return
        self.on_status(f"PNG を保存しました：{os.path.basename(path)}")
