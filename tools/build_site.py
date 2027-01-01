#!/usr/bin/env python3
"""Generate static English site page and server-rendered node cards."""
import html
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"

LABELS = {
    "zh": {
        "seed": "种子节点", "peer": "联邦节点", "online": "在线", "unreachable": "不可达",
        "conflict": "域名冲突", "exception": "例外", "exception_hint": "历史例外：与种子节点同域名", "onion": "洋葱地址", "key": "公钥指纹", "policy": "策略",
        "allowlist": "白名单", "open": "开放", "updated": "更新时间",
        "empty": "目录中还没有节点",
    },
    "en": {
        "seed": "Seed node", "peer": "Peer node", "online": "Online", "unreachable": "Unreachable",
        "conflict": "Domain conflict", "exception": "Exception", "exception_hint": "Legacy exception: shares domain with seed", "onion": "Onion address", "key": "Key ID", "policy": "Policy",
        "allowlist": "Allowlist", "open": "Open", "updated": "Updated",
        "empty": "No nodes in the directory yet",
    },
}


def esc(value):
    return html.escape(str(value), quote=True)


def render_node_card(node, lang):
    labels = LABELS[lang]
    name = node.get("name") or node.get("domain") or "node"
    domain = node.get("domain") or ""
    onion = node.get("onion") or ""
    seed = bool(node.get("seed"))
    online = not node.get("status") or node.get("status") == "ok"
    role_class = "seed" if seed else "peer"
    role_text = labels["seed"] if seed else labels["peer"]
    status_class = "status-dot" if online else "status-dot offline"
    status_text = labels["online"] if online else labels["unreachable"]
    title = f"<strong>{esc(name)}</strong>"
    if domain:
        title += f'<span class="node-domain">@{esc(domain)}</span>'
    rows = [f'<span class="node-k">{esc(labels["onion"])}</span><span class="node-v">{esc(onion)}</span>']
    if node.get("key_id"):
        rows.append(f'<span class="node-k">{esc(labels["key"])}</span><span class="node-v">{esc(node["key_id"])}</span>')
    if node.get("smtp_port"):
        rows.append(f'<span class="node-k">SMTP</span><span class="node-v">{esc(node["smtp_port"])}</span>')
    if node.get("policy"):
        policy = labels["allowlist"] if node.get("policy") == "allowlist" else labels["open"]
        rows.append(f'<span class="node-k">{esc(labels["policy"])}</span><span class="node-v">{esc(policy)}</span>')
    return (
        '<article class="node-card">'
        '<div class="node-head">'
        f'<div class="node-title">{title}</div>'
        '<div class="node-badges">'
        f'<span class="node-badge {role_class}">{esc(role_text)}</span>'
        + (f'<span class="node-badge exception" title="{esc(labels["exception_hint"])}">{esc(labels["exception"])}</span>' if node.get("exception") else (f'<span class="node-badge warn">{esc(labels["conflict"])}</span>' if node.get("domain_conflict") else ""))
        + f'<span class="node-badge"><span class="{status_class}"></span>{esc(status_text)}</span>'
        '</div></div>'
        f'<div class="node-rows">{"".join(rows)}</div>'
        '</article>'
    )


def render_nodes(data, lang):
    nodes = data.get("nodes") if isinstance(data.get("nodes"), list) else []
    if not nodes:
        return f'<p class="nodes-status">{esc(LABELS[lang]["empty"])}</p>'
    return "\n          ".join(render_node_card(n, lang) for n in nodes if isinstance(n, dict))


def updated_text(data, lang):
    updated = data.get("updated")
    if not updated:
        return ""
    try:
        when = time.strftime("%Y/%m/%d %H:%M", time.localtime(float(updated)))
    except Exception:
        when = str(updated)
    return f'{LABELS[lang]["updated"]} · {when}'


def inject_nodes(text, data, lang):
    nodes = data.get("nodes") if isinstance(data.get("nodes"), list) else []
    pattern = r"<!-- NODES_START -->.*?<!-- NODES_END -->"
    if not re.search(pattern, text, re.S):
        raise SystemExit("NODES_START/NODES_END markers not found in site/index.html")
    replacement = "<!-- NODES_START -->\n          " + render_nodes(data, lang) + "\n          <!-- NODES_END -->"
    text = re.sub(pattern, lambda _m: replacement, text, count=1, flags=re.S)
    text = re.sub(r'(<span class="stat-num" id="stat-nodes">)\d+(</span>)',
                  lambda m: m.group(1) + str(len(nodes)) + m.group(2), text, count=1)
    upd = updated_text(data, lang)
    text = re.sub(r'(<span id="nodes-updated" class="muted">).*?(</span>)',
                  lambda m: m.group(1) + esc(upd) + m.group(2), text, count=1, flags=re.S)
    return text


def parse_i18n(js):
    m = re.search(r"const I18N\s*=\s*(\{[\s\S]*?\n  \});", js)
    if not m:
        raise SystemExit("I18N block not found in site/app.js")
    block = m.group(1)
    out = {}
    for lang in ("zh", "en"):
        i = block.find(lang + ":")
        if i < 0:
            raise SystemExit(f"I18N {lang} not found")
        j = block.find("{", i)
        depth = 0
        in_str = False
        escaped = False
        for k in range(j, len(block)):
            ch = block[k]
            if in_str:
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        out[lang] = json.loads(block[j:k + 1])
                        break
        if lang not in out:
            raise SystemExit(f"I18N {lang} parse failed")
    return out


def make_en(zh_html, en, data):
    t = zh_html
    t = t.replace('<html lang="zh-CN" data-lang="zh">', '<html lang="en" data-lang="en">', 1)
    t = re.sub(r"<title>.*?</title>",
               lambda _m: "<title>" + html.escape(en["meta.title"]) + "</title>", t, count=1, flags=re.S)
    for pat, key in (
        (r'(<meta name="description" content=")[^"]*(")', "meta.desc"),
        (r'(<meta property="og:title" content=")[^"]*(")', "meta.title"),
        (r'(<meta property="og:description" content=")[^"]*(")', "meta.desc"),
    ):
        val = html.escape(en[key], quote=True)
        t = re.sub(pat, lambda m, v=val: m.group(1) + v + m.group(2), t, count=1)
    missing = []

    def repl_i18n(m):
        open_tag, tag, key = m.group(1), m.group(2), m.group(3)
        if key not in en:
            missing.append(key)
            return m.group(0)
        return open_tag + html.escape(en[key]) + "</" + tag + ">"

    t = re.sub(r'(<([a-zA-Z][a-zA-Z0-9]*)\b[^>]*\bdata-i18n="([^"]+)"[^>]*>)(.*?)(</\2>)',
               repl_i18n, t, flags=re.S)

    def repl_aria(m):
        tag = m.group(0)
        key = m.group(2)
        if key not in en:
            missing.append(key)
            return tag
        val = html.escape(en[key], quote=True)
        if 'aria-label="' in tag:
            return re.sub(r'aria-label="[^"]*"', lambda _m: 'aria-label="' + val + '"', tag, count=1)
        return tag[:-1] + ' aria-label="' + val + '">'

    t = re.sub(r'(<[^>]*\bdata-i18n-aria="([^"]+)"[^>]*>)', repl_aria, t)
    if missing:
        raise SystemExit("Missing English translations: " + ", ".join(sorted(set(missing))))
    zh_btn = '<a class="lang-btn" id="lang-btn" href="index_en.html" aria-label="Switch to English">EN</a>'
    en_btn = '<a class="lang-btn" id="lang-btn" href="index.html" aria-label="切换到中文">中文</a>'
    if zh_btn not in t:
        raise SystemExit("language button markup not found")
    t = t.replace(zh_btn, en_btn, 1)
    t = t.replace('id="install-guide-link" href="https://github.com/torweb321/onion-post/blob/main/README_zh.md"',
                  'id="install-guide-link" href="https://github.com/torweb321/onion-post/blob/main/README.md"')
    t = t.replace('id="footer-docs-link" href="https://github.com/torweb321/onion-post/blob/main/README_zh.md"',
                  'id="footer-docs-link" href="https://github.com/torweb321/onion-post/blob/main/README.md"')
    t = inject_nodes(t, data, "en")
    return t


def main():
    nodes_path = ROOT / "nodes.json"
    if not nodes_path.exists():
        nodes_path = SITE / "nodes.json"
    data = json.loads(nodes_path.read_text(encoding="utf-8"))
    (SITE / "nodes.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    zh_path = SITE / "index.html"
    zh = inject_nodes(zh_path.read_text(encoding="utf-8"), data, "zh")
    zh_path.write_text(zh, encoding="utf-8")
    i18n = parse_i18n((SITE / "app.js").read_text(encoding="utf-8"))
    en_html = make_en(zh, i18n["en"], data)
    (SITE / "index_en.html").write_text(en_html, encoding="utf-8")
    print(f"site built: {len(data.get('nodes', []))} nodes, index.html + index_en.html")


if __name__ == "__main__":
    main()
