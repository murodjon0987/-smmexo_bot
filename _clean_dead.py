import io

p = "main.py"
with io.open(p, "r", encoding="utf-8", newline="") as f:
    lines = f.readlines()

start = end = None
for i, ln in enumerate(lines):
    if start is None and ln.startswith('@dp.callback_query(F.data == "back_to_plats")'):
        start = i
    if start is not None and ln.startswith('@dp.callback_query(F.data.startswith("srv:"))'):
        end = i
        break

if start is None or end is None or end <= start:
    raise SystemExit("markers not found")

del lines[start:end]
with io.open(p, "w", encoding="utf-8", newline="") as f:
    f.writelines(lines)
print(f"removed {end - start} dead lines")
