import os
import tkinter as tk
from tkinter import filedialog, messagebox
from PIL import Image, ImageTk

VALID_TYPES = [("Image files", "*.jpg *.jpeg *.png *.bmp *.webp"), ("All files", "*.*")]
HANDLE_RADIUS = 8
MIN_BOX_PX = 8

BoxType = tuple[int, int, int, int]
SnapshotType = tuple[BoxType | None, list[BoxType]]


class CropApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("1:1 Dataset Cropper")
        self.root.geometry("1120x820")

        self.image_path: str | None = None
        self.root_dir: str = ""
        self.output_dir: str | None = None
        self.file_prefix: str = "crop"
        self.saved_counter: int = 0

        # Image & canvas mapping state
        self.orig_size: tuple[int, int] = (0, 0)
        self.disp_rect: tuple[int, int, int, int] = (0, 0, 0, 0)
        self.tk_image: ImageTk.PhotoImage | None = None

        # Boxes in canvas coordinates
        self.active_box: BoxType | None = None
        self.queued_boxes: list[BoxType] = []
        self.saved_boxes: list[BoxType] = []

        # History stack for Ctrl+Z
        self.undo_stack: list[SnapshotType] = []

        # Interaction state
        self.drag_mode: str | None = None
        self.resize_corner: str | None = None
        self.anchor_pt: tuple[int, int] = (0, 0)
        self.drag_start: tuple[int, int] = (0, 0)
        self.box_start: BoxType | None = None
        self.pre_gesture_snapshot: SnapshotType | None = None

        self._build_ui()
        self._bind_events()
        self.update_status()

    def _build_ui(self):
        top_frame = tk.Frame(self.root, padx=10, pady=8)
        top_frame.pack(fill=tk.X)

        btn_select = tk.Button(top_frame, text="Select Image", command=self.select_image)
        btn_select.pack(side=tk.LEFT, padx=(0, 8))

        tk.Label(top_frame, text="Save To:").pack(side=tk.LEFT, padx=(2, 4))
        self.root_entry = tk.Entry(top_frame, width=24)
        self.root_entry.pack(side=tk.LEFT, padx=(0, 4))

        btn_browse = tk.Button(top_frame, text="Browse", command=self.browse_root_folder)
        btn_browse.pack(side=tk.LEFT, padx=(0, 8))

        tk.Label(top_frame, text="Subfolder (optional):").pack(side=tk.LEFT, padx=(2, 4))
        self.folder_entry = tk.Entry(top_frame, width=14)
        self.folder_entry.pack(side=tk.LEFT, padx=(0, 6))

        btn_folder = tk.Button(top_frame, text="Set Folder", command=self.set_output_folder)
        btn_folder.pack(side=tk.LEFT, padx=(0, 10))

        self.status_label = tk.Label(top_frame, text="No image loaded | Folder: not set", anchor="w")
        self.status_label.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Action & shortcut bar
        action_frame = tk.Frame(self.root, padx=10, pady=4)
        action_frame.pack(fill=tk.X)

        tk.Button(action_frame, text="Add to Queue [A]", command=self.add_to_queue).pack(side=tk.LEFT, padx=(0, 5))
        tk.Button(action_frame, text="Save Crops [S / Space]", command=self.save_crops).pack(side=tk.LEFT, padx=(0, 5))
        tk.Button(action_frame, text="Undo [Ctrl+Z]", command=self.undo_last).pack(side=tk.LEFT, padx=(0, 5))
        tk.Button(action_frame, text="Clear [R]", command=self.clear_unsaved).pack(side=tk.LEFT, padx=(0, 12))

        tk.Label(
            action_frame,
            text="Drag: draw 1:1  |  Inside: move  |  Corner: resize (1:1)",
            fg="#555555",
            anchor="w"
        ).pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Canvas area
        canvas_frame = tk.Frame(self.root, bg="#222222", padx=8, pady=8)
        canvas_frame.pack(fill=tk.BOTH, expand=True)

        self.canvas = tk.Canvas(canvas_frame, bg="#1e1e1e", highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)

    def _bind_events(self):
        self.canvas.bind("<Configure>", lambda _e: self.redraw())
        self.canvas.bind("<ButtonPress-1>", self.on_mouse_down)
        self.canvas.bind("<B1-Motion>", self.on_mouse_move)
        self.canvas.bind("<ButtonRelease-1>", self.on_mouse_up)
        self.canvas.bind("<Motion>", self.on_mouse_hover)
        self.root.bind_all("<Key>", self.on_key_press)

    def browse_root_folder(self):
        initial = self.root_dir if (self.root_dir and os.path.isdir(self.root_dir)) else os.getcwd()
        selected = filedialog.askdirectory(title="Select folder to save cropped images", initialdir=initial)
        if not selected:
            return
        self.root_dir = os.path.normpath(selected)
        self.root_entry.delete(0, tk.END)
        self.root_entry.insert(0, self.root_dir)
        self._resolve_output_path(create=False)
        self.update_status()

    def _resolve_output_path(self, create: bool) -> bool:
        typed_root = self.root_entry.get().strip()
        if not typed_root:
            self.root_dir = ""
            self.output_dir = None
            self.saved_counter = 0
            return False

        self.root_dir = os.path.normpath(typed_root)
        raw_sub = self.folder_entry.get().strip()

        if not raw_sub:
            self.output_dir = self.root_dir
            self.file_prefix = "crop"
        else:
            safe_sub = "".join(c for c in raw_sub if c.isalnum() or c in ("_", "-")).strip("_-")
            if not safe_sub:
                messagebox.showwarning("Invalid Name", "Use letters, numbers, '_' or '-' for the subfolder name.")
                return False
            self.folder_entry.delete(0, tk.END)
            self.folder_entry.insert(0, safe_sub)
            self.output_dir = os.path.join(self.root_dir, safe_sub)
            self.file_prefix = safe_sub

        if create:
            os.makedirs(self.output_dir, exist_ok=True)
        self._sync_counter_from_folder()
        return True

    def _push_undo(self, snapshot: SnapshotType | None = None):
        if snapshot is None:
            snapshot = (self.active_box, list(self.queued_boxes))
        if self.undo_stack and self.undo_stack[-1] == snapshot:
            return
        self.undo_stack.append(snapshot)
        if len(self.undo_stack) > 50:
            self.undo_stack.pop(0)

    def on_key_press(self, event: tk.Event):
        focused = self.root.focus_get()
        if focused in (self.folder_entry, self.root_entry):
            if event.keysym == "Return":
                self.set_output_folder()
                self.canvas.focus_set()
            return

        is_ctrl = bool(event.state & 0x4)
        key = event.keysym.lower()

        if (is_ctrl and key == "z") or key == "z":
            self.undo_last()
        elif key == "a" or event.keysym == "Return":
            self.add_to_queue()
        elif key == "s" or event.keysym == "space":
            self.save_crops()
        elif key == "r":
            self.clear_unsaved()

    def _sync_counter_from_folder(self):
        if not self.output_dir or not os.path.isdir(self.output_dir):
            self.saved_counter = 0
            return
        files = [f for f in os.listdir(self.output_dir) if f.lower().endswith(".png")]
        self.saved_counter = len(files)

    def select_image(self):
        path = filedialog.askopenfilename(title="Select sheet image", filetypes=VALID_TYPES)
        if not path:
            return
        self.image_path = path
        self.active_box = None
        self.queued_boxes.clear()
        self.saved_boxes.clear()
        self.undo_stack.clear()
        self.redraw()
        self.update_status()

    def set_output_folder(self):
        if not self.root_entry.get().strip():
            messagebox.showwarning("Missing Save Folder", "Please select or enter a 'Save To' folder first.")
            return
        if self._resolve_output_path(create=True):
            self.update_status()

    def add_to_queue(self):
        if not self.active_box:
            return
        x1, y1, x2, y2 = self.active_box
        if (x2 - x1) >= MIN_BOX_PX and (y2 - y1) >= MIN_BOX_PX:
            self._push_undo()
            self.queued_boxes.append(self.active_box)
            self.active_box = None
            self.redraw()
            self.update_status()

    def undo_last(self):
        if not self.undo_stack:
            return
        prev_active, prev_queued = self.undo_stack.pop()
        self.active_box = prev_active
        self.queued_boxes = list(prev_queued)
        self.redraw()
        self.update_status()

    def clear_unsaved(self):
        if self.active_box is None and not self.queued_boxes:
            return
        self._push_undo()
        self.active_box = None
        self.queued_boxes.clear()
        self.redraw()
        self.update_status()

    def _clamp_pt_to_image(self, x: int, y: int) -> tuple[int, int]:
        ix1, iy1, ix2, iy2 = self.disp_rect
        if ix2 <= ix1 or iy2 <= iy1:
            return x, y
        return max(ix1, min(ix2 - 1, x)), max(iy1, min(iy2 - 1, y))

    def _canvas_box_to_orig_square(self, box: BoxType) -> BoxType | None:
        ix1, iy1, ix2, iy2 = self.disp_rect
        iw, ih = self.orig_size
        disp_w = ix2 - ix1
        disp_h = iy2 - iy1

        if disp_w <= 0 or disp_h <= 0 or iw <= 0 or ih <= 0:
            return None

        bx1 = max(ix1, min(ix2, box[0]))
        by1 = max(iy1, min(iy2, box[1]))
        bx2 = max(ix1, min(ix2, box[2]))
        by2 = max(iy1, min(iy2, box[3]))

        if (bx2 - bx1) < 6 or (by2 - by1) < 6:
            return None

        scale_x = iw / disp_w
        scale_y = ih / disp_h

        ox1 = int(round((bx1 - ix1) * scale_x))
        oy1 = int(round((by1 - iy1) * scale_y))
        ox2 = int(round((bx2 - ix1) * scale_x))
        oy2 = int(round((by2 - iy1) * scale_y))

        ox1 = max(0, min(iw - 1, ox1))
        oy1 = max(0, min(ih - 1, oy1))
        ox2 = max(0, min(iw, ox2))
        oy2 = max(0, min(ih, oy2))

        side = min(ox2 - ox1, oy2 - oy1)
        if side < 4:
            return None

        return ox1, oy1, ox1 + side, oy1 + side

    def save_crops(self):
        if not self.image_path:
            return

        if not self.root_entry.get().strip():
            messagebox.showwarning("Missing Save Folder", "Please select or enter a 'Save To' folder before saving.")
            return

        if not self._resolve_output_path(create=True) or not self.output_dir:
            return

        boxes_to_save = list(self.queued_boxes)
        if self.active_box:
            x1, y1, x2, y2 = self.active_box
            if (x2 - x1) >= MIN_BOX_PX and (y2 - y1) >= MIN_BOX_PX:
                boxes_to_save.append(self.active_box)

        if not boxes_to_save:
            return

        saved_in_this_call: list[BoxType] = []

        try:
            with Image.open(self.image_path) as im:
                rgb_im = im.convert("RGB")
                for box in boxes_to_save:
                    orig_sq = self._canvas_box_to_orig_square(box)
                    if not orig_sq:
                        continue
                    self.saved_counter += 1
                    filename = f"{self.file_prefix}_{self.saved_counter:03d}.png"
                    out_path = os.path.join(self.output_dir, filename)
                    cropped = rgb_im.crop(orig_sq)
                    cropped.save(out_path, format="PNG")
                    saved_in_this_call.append(box)
        except Exception as exc:
            messagebox.showerror("Save Error", f"Failed to save cropped image:\n{exc}")
            return

        if saved_in_this_call:
            self.saved_boxes.extend(saved_in_this_call)

        self.queued_boxes.clear()
        self.active_box = None
        self.undo_stack.clear()
        self.redraw()
        self.update_status()

    def _get_corner_at(self, x: int, y: int) -> str | None:
        if not self.active_box:
            return None
        x1, y1, x2, y2 = self.active_box
        corners = {
            "nw": (x1, y1),
            "ne": (x2, y1),
            "sw": (x1, y2),
            "se": (x2, y2),
        }
        for name, (cx, cy) in corners.items():
            if abs(x - cx) <= HANDLE_RADIUS and abs(y - cy) <= HANDLE_RADIUS:
                return name
        return None

    def _point_in_box(self, x: int, y: int) -> bool:
        if not self.active_box:
            return False
        x1, y1, x2, y2 = self.active_box
        return x1 <= x <= x2 and y1 <= y <= y2

    def on_mouse_hover(self, event: tk.Event):
        if not self.image_path:
            self.canvas.config(cursor="arrow")
            return
        corner = self._get_corner_at(event.x, event.y)
        if corner in ("nw", "se"):
            self.canvas.config(cursor="size_nw_se")
        elif corner in ("ne", "sw"):
            self.canvas.config(cursor="size_ne_sw")
        elif self._point_in_box(event.x, event.y):
            self.canvas.config(cursor="fleur")
        else:
            self.canvas.config(cursor="crosshair")

    def on_mouse_down(self, event: tk.Event):
        if not self.image_path:
            return
        self.canvas.focus_set()

        x, y = event.x, event.y
        self.drag_start = (x, y)
        self.box_start = self.active_box
        self.pre_gesture_snapshot = (self.active_box, list(self.queued_boxes))

        corner = self._get_corner_at(x, y)
        if corner and self.active_box:
            x1, y1, x2, y2 = self.active_box
            self.drag_mode = "resizing"
            self.resize_corner = corner
            anchors = {
                "nw": (x2, y2),
                "ne": (x1, y2),
                "sw": (x2, y1),
                "se": (x1, y1),
            }
            self.anchor_pt = anchors[corner]
        elif self._point_in_box(x, y) and self.active_box:
            self.drag_mode = "moving"
        else:
            cx, cy = self._clamp_pt_to_image(x, y)
            self.drag_mode = "drawing"
            self.anchor_pt = (cx, cy)
            self.active_box = (cx, cy, cx, cy)
            self.redraw()

    def on_mouse_move(self, event: tk.Event):
        if not self.image_path or not self.drag_mode:
            return

        ix1, iy1, ix2, iy2 = self.disp_rect
        if ix2 <= ix1 or iy2 <= iy1:
            return

        x, y = self._clamp_pt_to_image(event.x, event.y)

        if self.drag_mode in ("drawing", "resizing"):
            ax, ay = self.anchor_pt
            dx = x - ax
            dy = y - ay
            side = max(abs(dx), abs(dy))

            max_w = (ix2 - 1 - ax) if dx >= 0 else (ax - ix1)
            max_h = (iy2 - 1 - ay) if dy >= 0 else (ay - iy1)
            side = max(1, min(side, max_w, max_h))

            ex = ax + (side if dx >= 0 else -side)
            ey = ay + (side if dy >= 0 else -side)

            self.active_box = (min(ax, ex), min(ay, ey), max(ax, ex), max(ay, ey))
            self.redraw()

        elif self.drag_mode == "moving" and self.box_start:
            bx1, by1, bx2, by2 = self.box_start
            side = bx2 - bx1
            dx = x - self.drag_start[0]
            dy = y - self.drag_start[1]

            nx1 = max(ix1, min(ix2 - 1 - side, bx1 + dx))
            ny1 = max(iy1, min(iy2 - 1 - side, by1 + dy))
            self.active_box = (nx1, ny1, nx1 + side, ny1 + side)
            self.redraw()

    def on_mouse_up(self, _event: tk.Event):
        if self.active_box:
            x1, y1, x2, y2 = self.active_box
            if (x2 - x1) < MIN_BOX_PX or (y2 - y1) < MIN_BOX_PX:
                self.active_box = None

        if self.pre_gesture_snapshot is not None:
            prev_active, _ = self.pre_gesture_snapshot
            if prev_active != self.active_box:
                self._push_undo(self.pre_gesture_snapshot)

        self.pre_gesture_snapshot = None
        self.drag_mode = None
        self.resize_corner = None
        self.box_start = None
        self.redraw()

    def _draw_overlays(self):
        for sx1, sy1, sx2, sy2 in self.saved_boxes:
            self.canvas.create_rectangle(sx1, sy1, sx2, sy2, outline="#ff4d4d", width=2, tags="overlay")

        for idx, (qx1, qy1, qx2, qy2) in enumerate(self.queued_boxes, start=1):
            self.canvas.create_rectangle(qx1, qy1, qx2, qy2, outline="#ffd400", width=2, tags="overlay")
            self.canvas.create_text(
                qx1 + 12, qy1 + 12,
                text=str(idx), fill="#ffd400", font=("Arial", 10, "bold"), tags="overlay"
            )

        if self.active_box:
            x1, y1, x2, y2 = self.active_box
            self.canvas.create_rectangle(x1, y1, x2, y2, outline="#00ff66", width=2, tags="overlay")
            r = 5
            for cx, cy in ((x1, y1), (x2, y1), (x1, y2), (x2, y2)):
                self.canvas.create_rectangle(
                    cx - r, cy - r, cx + r, cy + r,
                    fill="#00ff66", outline="#003311", width=1, tags="overlay"
                )

    def redraw(self):
        self.canvas.delete("all")
        if not self.image_path:
            return

        cw = self.canvas.winfo_width()
        ch = self.canvas.winfo_height()
        if cw <= 10 or ch <= 10:
            return

        try:
            with Image.open(self.image_path) as im:
                rgb_im = im.convert("RGB")
                iw, ih = rgb_im.size
                self.orig_size = (iw, ih)

                scale = min(cw / iw, ch / ih)
                disp_w = max(1, int(iw * scale))
                disp_h = max(1, int(ih * scale))
                resized = rgb_im.resize((disp_w, disp_h), Image.Resampling.LANCZOS)
                self.tk_image = ImageTk.PhotoImage(resized)

                x_offset = (cw - disp_w) // 2
                y_offset = (ch - disp_h) // 2
                self.disp_rect = (x_offset, y_offset, x_offset + disp_w, y_offset + disp_h)

                self.canvas.create_image(x_offset, y_offset, anchor=tk.NW, image=self.tk_image)
        except Exception as exc:
            self.canvas.create_text(
                cw // 2, ch // 2,
                text=f"Failed to load image:\n{exc}",
                fill="#ff6b6b", justify=tk.CENTER
            )
            return

        self._draw_overlays()

    def update_status(self):
        folder_txt = self.output_dir if self.output_dir else "not set"
        if not self.image_path:
            img_txt = "No image loaded"
        else:
            name = os.path.basename(self.image_path)
            img_txt = f"Image: {name}"
        self.status_label.config(
            text=f"{img_txt} | Queue: {len(self.queued_boxes)} | Saved: {self.saved_counter} | Folder: {folder_txt}"
        )


if __name__ == "__main__":
    root = tk.Tk()
    app = CropApp(root)
    root.mainloop()