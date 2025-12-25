import re
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext
from pathlib import Path

# ===== 默认参数 =====
DEFAULT_GAP = 1.0  # 秒

time_pattern = re.compile(r"(\d+):(\d+):(\d+),(\d+)")

# ===== 时间处理 =====
def time_to_seconds(t):
    h, m, s, ms = map(int, t)
    return h * 3600 + m * 60 + s + ms / 1000.0

def format_mmss(t):
    m = int(t // 60)
    s = t % 60
    return f"{m:02d}:{s:05.2f}"

# ===== SRT 解析（含文本）=====
def parse_srt(path):
    entries = []
    with open(path, "r", encoding="utf-8") as f:
        lines = [l.rstrip("\n") for l in f]

    i = 0
    while i < len(lines):
        if "-->" in lines[i]:
            start_str, end_str = lines[i].split(" --> ")
            start = time_to_seconds(time_pattern.findall(start_str)[0])
            end   = time_to_seconds(time_pattern.findall(end_str)[0])

            text_lines = []
            i += 1
            while i < len(lines) and lines[i].strip():
                text_lines.append(lines[i])
                i += 1

            text = "\n".join(text_lines)
            entries.append((start, end, text))
        i += 1

    return entries

# ===== 按间隔分板块 =====
def split_blocks(entries, gap_threshold):
    blocks = []

    cur_start, cur_end, cur_last_text = entries[0]

    for start, end, text in entries[1:]:
        gap = start - cur_end
        if gap >= gap_threshold:
            blocks.append((cur_start, cur_end, cur_last_text))
            cur_start, cur_end, cur_last_text = start, end, text
        else:
            cur_end = max(cur_end, end)
            cur_last_text = text

    blocks.append((cur_start, cur_end, cur_last_text))
    return blocks

# ===== UI 回调 =====
def choose_srt():
    path = filedialog.askopenfilename(
        title="选择 SRT 文件",
        filetypes=[("Subtitle Files", "*.srt")]
    )
    if path:
        entry_path.delete(0, tk.END)
        entry_path.insert(0, path)
        analyze()

def analyze():
    srt_path = entry_path.get().strip()
    if not Path(srt_path).is_file():
        return

    try:
        gap = float(entry_gap.get())
    except ValueError:
        messagebox.showerror("错误", "请输入正确的间隔秒数")
        return

    entries = parse_srt(srt_path)
    if not entries:
        messagebox.showerror("错误", "未解析到字幕内容")
        return

    blocks = split_blocks(entries, gap)

    preview.config(state="normal")
    preview.delete("1.0", tk.END)

    total = 0.0
    for i, (start, end, last_text) in enumerate(blocks, 1):
        dur = end - start
        total += dur

        preview.insert(
            tk.END,
            f"板块 {i}\n"
            f"  时间：{format_mmss(start)} → {format_mmss(end)}  |  {dur:.2f} s\n"
            # f"  最后一句：{last_text}\n\n"
        )

    preview.config(state="disabled")

    label_blocks.config(text=f"板块数量：{len(blocks)}")
    label_total.config(text=f"总有效时长：{format_mmss(total)}")

# ===== UI =====
root = tk.Tk()
root.title("SRT 板块分析工具")
root.geometry("820x480")
root.resizable(False, False)

# 左侧
left = tk.Frame(root)
left.pack(side="left", fill="y", padx=10, pady=10)

tk.Label(left, text="SRT 文件：").pack(anchor="w")
frame_file = tk.Frame(left)
frame_file.pack(fill="x")
entry_path = tk.Entry(frame_file, width=34)
entry_path.pack(side="left", fill="x", expand=True)
tk.Button(frame_file, text="浏览...", command=choose_srt).pack(side="left", padx=5)

tk.Label(left, text="分板块间隔阈值（秒）：").pack(anchor="w", pady=(10, 0))
entry_gap = tk.Entry(left, width=8)
entry_gap.pack(anchor="w")
entry_gap.insert(0, str(DEFAULT_GAP))

label_blocks = tk.Label(left, text="板块数量：—", fg="#555")
label_blocks.pack(anchor="w", pady=(10, 2))

label_total = tk.Label(left, text="总有效时长：—", fg="#555")
label_total.pack(anchor="w", pady=(0, 10))

tk.Button(
    left,
    text="重新统计",
    command=analyze,
    bg="#4CAF50",
    fg="white",
    height=2
).pack(fill="x", pady=10)

# 右侧预览
right = tk.LabelFrame(root, text="板块统计结果（只读）")
right.pack(side="right", fill="both", expand=True, padx=10, pady=10)

preview = scrolledtext.ScrolledText(
    right,
    wrap="word",
    state="disabled",
    font=("SimSun", 10)
)
preview.pack(fill="both", expand=True)

root.mainloop()
