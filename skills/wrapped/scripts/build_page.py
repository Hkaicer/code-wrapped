"""Fill the Wrapped template with a stats JSON and write a standalone HTML page.

Usage: python -I -X utf8 build_page.py stats.json out.html
"""
import json, os, sys

def main():
    if len(sys.argv) != 3:
        sys.exit("Usage: build_page.py stats.json out.html")
    src, out = sys.argv[1], sys.argv[2]
    with open(src, encoding="utf-8") as f:
        data = json.load(f)
    tpl_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "template.html")
    with open(tpl_path, encoding="utf-8") as f:
        tpl = f.read()
    marker = "/*__WRAPPED_DATA__*/null"
    if marker not in tpl:
        sys.exit("Template is missing the data marker.")
    # Escape so no value can close the <script> element or start an HTML comment.
    blob = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    html = tpl.replace(marker, blob).replace("<title>My Claude Wrapped</title>", f"<title>My Claude Wrapped {data['year']}</title>")
    with open(out, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"Wrote {out}")

if __name__ == "__main__":
    main()
