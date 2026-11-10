"""Stream an openFDA bulk JSON zip into newline-delimited JSON, keeping chosen fields."""
import io, json, sys, zipfile
src, dest, fields = sys.argv[1], sys.argv[2], sys.argv[3].split(",")
dec = json.JSONDecoder()
n = 0
with zipfile.ZipFile(src) as z, z.open(z.namelist()[0]) as raw, open(dest, "w", encoding="utf-8") as out:
    f = io.TextIOWrapper(raw, encoding="utf-8")
    buf = ""
    # advance to the start of the results array
    while '"results"' not in buf:
        buf += f.read(1 << 20)
    buf = buf[buf.index("[", buf.index('"results"')) + 1:]
    eof = False
    while True:
        buf = buf.lstrip(" \r\n\t,")
        if buf.startswith("]"):
            break
        try:
            obj, end = dec.raw_decode(buf)
        except json.JSONDecodeError:
            chunk = f.read(1 << 20)
            if not chunk:
                break
            buf += chunk
            continue
        out.write(json.dumps({k: obj.get(k) for k in fields}) + "\n")
        n += 1
        buf = buf[end:]
        if len(buf) < (1 << 16):
            buf += f.read(1 << 20)
print(dest, n)
