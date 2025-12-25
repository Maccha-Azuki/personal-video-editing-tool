import os
import re
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, simpledialog

# ================== 参数 ==================
LONG_TEXT_THRESHOLD = 25
AUTO_SPLIT_THRESHOLD = 40
PUNCS = "，。；？！"

SPLIT_NONE   = "不拆分"
SPLIT_AUTO   = "自动拆分"
SPLIT_MANUAL = "手动拆分"

# ================== 全局状态 ==================
manual_splits = {}      # key: 原始 block idx, value: [part1, part2, ...]
current_blocks = []     # 当前 TXT 解析出来的原始 blocks
expanded_blocks = []    # 当前“展开后”的字幕列表（预览/生成一致）
expanded_meta = []      # 与 expanded_blocks 对齐：每条字幕来自哪个 orig_idx、在该 orig 的第几个 part
span_table = []         # 与 expanded_blocks 对齐：每条字幕在 Text 中的(start,end)区间，用于命中测试


# ================== 工具函数 ==================
def format_time(t):
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = int(t % 60)
    ms = int((t - int(t)) * 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"

def format_simple_time(t):
    m = int(t // 60)
    s = int(t % 60)
    return f"{m:02}:{s:02}"

def count_chars(text):
    return len(text.replace("\n", "").replace(" ", ""))

def parse_blocks(txt_path):
    with open(txt_path, "r", encoding="utf-8") as f:
        content = f.read().strip()
    return [b.strip() for b in content.split("\n\n") if b.strip()]

# ================== 自动拆分 ==================
def auto_split_block(block, threshold):
    if count_chars(block) <= threshold:
        return [block]

    parts = re.split(f"([{PUNCS}])", block)
    result, buf = [], ""

    for p in parts:
        buf += p
        if count_chars(buf) >= threshold:
            result.append(buf.strip())
            buf = ""

    if buf.strip():
        result.append(buf.strip())

    # 兜底：仍然过长，硬切
    if len(result) == 1 and count_chars(result[0]) > threshold:
        text = result[0]
        mid = len(text) // 2
        return [text[:mid].strip(), text[mid:].strip()]

    return result

# ================== 展开逻辑（核心：返回 texts + meta） ==================
def build_expanded(blocks):
    mode = split_mode_var.get()
    texts = []
    meta = []

    for orig_idx, block in enumerate(blocks):
        if mode == SPLIT_NONE:
            texts.append(block)
            meta.append({"orig_idx": orig_idx, "part_idx": 0})

        elif mode == SPLIT_AUTO:
            parts = auto_split_block(block, AUTO_SPLIT_THRESHOLD)
            for j, p in enumerate(parts):
                texts.append(p)
                meta.append({"orig_idx": orig_idx, "part_idx": j})

        elif mode == SPLIT_MANUAL:
            parts = manual_splits.get(orig_idx, [block])
            for j, p in enumerate(parts):
                texts.append(p)
                meta.append({"orig_idx": orig_idx, "part_idx": j})

    return texts, meta

# ================== 预览刷新 ==================
def refresh_preview():
    path = entry_path.get().strip()
    if os.path.isfile(path):
        update_preview(path)

def update_preview(path):
    global current_blocks, expanded_blocks, expanded_meta, span_table

    current_blocks = parse_blocks(path)
    expanded_blocks, expanded_meta = build_expanded(current_blocks)

    preview_text.config(state="normal")
    preview_text.delete("1.0", tk.END)

    span_table = []

    total_duration = 0.0
    dur_mode = duration_mode_var.get()

    try:
        fixed_duration = float(entry_fixed.get())
        per_char = float(entry_per_char.get())
        min_dur = float(entry_min.get())
        max_dur = float(entry_max.get())
    except ValueError:
        preview_text.insert(tk.END, "时间参数错误")
        preview_text.config(state="disabled")
        return

    for i, text in enumerate(expanded_blocks):
        chars = count_chars(text)

        if dur_mode == "fixed":
            duration = fixed_duration
        else:
            duration = max(min_dur, min(chars * per_char, max_dur))
        total_duration += duration

        # 长度标记
        tag = ""
        if chars >= AUTO_SPLIT_THRESHOLD:
            tag = "suggest"
        elif chars >= LONG_TEXT_THRESHOLD:
            tag = "warn"

        # —— 插入并记录区间（不靠 tag 定位点击）——
        start = preview_text.index("end-1c")  # 比 tk.END 更稳：end-1c 是最后一个字符位置
        preview_text.insert(tk.END, f"{i+1}. {text}\n\n")
        end = preview_text.index("end-1c")

        span_table.append((start, end))

        # 仅用于高亮，不用于定位
        if tag:
            preview_text.tag_add(tag, start, end)

        # 手动模式下，给已被手动拆分过的 orig 高亮一下（可选，但很实用）
        if split_mode_var.get() == SPLIT_MANUAL:
            orig_idx = expanded_meta[i]["orig_idx"]
            if orig_idx in manual_splits:
                preview_text.tag_add("manual", start, end)

    preview_text.config(state="disabled")

    label_count.config(text=f"预计字幕条数：{len(expanded_blocks)}")
    label_total_time.config(text=f"预计总时长：{format_simple_time(total_duration)}")

# ================== 命中测试：根据点击位置找第几条字幕 ==================
def hit_test_subtitle(index_str):
    # index_str: e.g. "12.5"
    for i, (start, end) in enumerate(span_table):
        if preview_text.compare(start, "<=", index_str) and preview_text.compare(index_str, "<=", end):
            return i
    return None

# ================== 双击手动拆分（修复版：不依赖 tag） ==================
def on_preview_double_click(event):
    if split_mode_var.get() != SPLIT_MANUAL:
        return

    if not current_blocks or not expanded_blocks:
        return

    index = preview_text.index(f"@{event.x},{event.y}")
    hit = hit_test_subtitle(index)
    if hit is None:
        return

    text = expanded_blocks[hit]
    orig_idx = expanded_meta[hit]["orig_idx"]
    part_idx = expanded_meta[hit]["part_idx"]

    new = simpledialog.askstring(
        "手动拆分",
        "使用 || 分割字幕：\n（例：第一句 || 第二句）",
        initialvalue=text
    )
    if not new:
        return

    parts = [p.strip() for p in new.split("||") if p.strip()]
    if len(parts) <= 1:
        return

    # 关键修复：manual_splits 以 orig_idx 为 key
    base_parts = manual_splits.get(orig_idx, [current_blocks[orig_idx]])

    # 继续拆分某一段：把该段替换成多个 parts（splice）
    if part_idx < 0 or part_idx >= len(base_parts):
        part_idx = min(max(part_idx, 0), len(base_parts) - 1)

    new_parts = base_parts[:part_idx] + parts + base_parts[part_idx + 1:]
    manual_splits[orig_idx] = new_parts

    refresh_preview()

# ================== 生成 SRT ==================
def generate_srt():
    txt_path = entry_path.get().strip()
    if not os.path.isfile(txt_path):
        messagebox.showerror("错误", "请选择 TXT 文件")
        return

    blocks = parse_blocks(txt_path)
    subs, _ = build_expanded(blocks)

    try:
        fixed_duration = float(entry_fixed.get())
        per_char = float(entry_per_char.get())
        min_dur = float(entry_min.get())
        max_dur = float(entry_max.get())
    except ValueError:
        messagebox.showerror("错误", "时间参数错误")
        return

    t = 0.0
    lines = []
    idx = 1
    dur_mode = duration_mode_var.get()

    for text in subs:
        chars = count_chars(text)
        if dur_mode == "fixed":
            duration = fixed_duration
        else:
            duration = max(min_dur, min(chars * per_char, max_dur))

        lines.extend([
            str(idx),
            f"{format_time(t)} --> {format_time(t + duration)}",
            text,
            ""
        ])
        t += duration
        idx += 1

    srt_path = os.path.splitext(txt_path)[0] + ".srt"
    with open(srt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    messagebox.showinfo("完成", f"SRT 已生成：\n{srt_path}")

# ================== 文件选择 ==================
def choose_file():
    path = filedialog.askopenfilename(
        title="选择字幕 TXT 文件",
        filetypes=[("Text Files", "*.txt")]
    )
    if path:
        entry_path.delete(0, tk.END)
        entry_path.insert(0, path)
        refresh_preview()

# ================== UI ==================
root = tk.Tk()
root.title("字幕生成工具（拆分模式版）")
root.geometry("860x500")
root.resizable(False, False)

left = tk.Frame(root)
left.pack(side="left", fill="y", padx=10)

tk.Label(left, text="字幕 TXT 文件：").pack(anchor="w")
frame_file = tk.Frame(left)
frame_file.pack(fill="x")
entry_path = tk.Entry(frame_file, width=38)
entry_path.pack(side="left", fill="x", expand=True)
tk.Button(frame_file, text="浏览...", command=choose_file).pack(side="left", padx=5)

label_count = tk.Label(left, text="预计字幕条数：—", fg="#555")
label_count.pack(anchor="w", pady=(5, 2))
label_total_time = tk.Label(left, text="预计总时长：—", fg="#555")
label_total_time.pack(anchor="w", pady=(0, 8))

tk.Label(left, text="字幕拆分方式：").pack(anchor="w")
split_mode_var = tk.StringVar(value=SPLIT_AUTO)
tk.OptionMenu(
    left,
    split_mode_var,
    SPLIT_NONE,
    SPLIT_AUTO,
    SPLIT_MANUAL,
    command=lambda _: refresh_preview()
).pack(fill="x", pady=(0, 8))

frame_mode = tk.LabelFrame(left, text="字幕时长模式")
frame_mode.pack(fill="x")
duration_mode_var = tk.StringVar(value="fixed")
tk.Radiobutton(frame_mode, text="固定时长", variable=duration_mode_var, value="fixed", command=refresh_preview).pack(anchor="w")
tk.Radiobutton(frame_mode, text="按字数计算", variable=duration_mode_var, value="auto", command=refresh_preview).pack(anchor="w")

frame_fixed = tk.Frame(left)
frame_fixed.pack(fill="x", pady=5)
tk.Label(frame_fixed, text="固定时长（秒）：").pack(side="left")
entry_fixed = tk.Entry(frame_fixed, width=8)
entry_fixed.pack(side="left", padx=5)
entry_fixed.insert(0, "3")

frame_auto = tk.LabelFrame(left, text="按字数参数")
frame_auto.pack(fill="x")

for label, name, default in [
    ("每字秒数：", "per_char", "0.2"),
    ("最短时长：", "min", "1.5"),
    ("最长时长：", "max", "4.0")
]:
    row = tk.Frame(frame_auto)
    row.pack(anchor="w")
    tk.Label(row, text=label).pack(side="left")
    e = tk.Entry(row, width=8)
    e.pack(side="left", padx=5)
    e.insert(0, default)
    globals()[f"entry_{name}"] = e

# 参数变化时可手动刷新（可选：你也可以加 trace）
tk.Button(left, text="刷新预览", command=refresh_preview).pack(fill="x", pady=(10, 0))

tk.Button(
    left,
    text="生成 SRT 字幕",
    command=generate_srt,
    bg="#54AF4C",
    fg="white",
    height=2
).pack(fill="x", pady=12)

right = tk.LabelFrame(root, text="字幕预览（手动拆分：双击某条字幕）")
right.pack(side="right", fill="both", expand=True, padx=10, pady=10)

preview_text = scrolledtext.ScrolledText(
    right,
    wrap="word",
    state="disabled",
    font=("SimSun", 10)
)
preview_text.pack(fill="both", expand=True)

preview_text.tag_config("warn", foreground="red")
preview_text.tag_config("suggest", foreground="#C08A00")
preview_text.tag_config("manual", underline=True)  # 已手动拆分的条目做个下划线提示

preview_text.bind("<Double-Button-1>", on_preview_double_click)

root.mainloop()
