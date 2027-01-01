#!/usr/bin/env bash
# 从种子目录节点同步公开节点列表到 nodes.json（可选 git 提交并推送）
# 用法: bash sync-directory.sh [--out FILE] [--push]
set -euo pipefail
BASE="$(cd "$(dirname "$0")" && pwd)"
SEED="${SEED_ONION:-hjgpdipiedartwqgrzjnwluwieyrvdioaimvds7fdnigajjvw2xy4cid.onion}"
SOCKS_HOST="${TOR_SOCKS_HOST:-127.0.0.1}"
SOCKS_PORT="${TOR_SOCKS_PORT:-9050}"
OUT="$BASE/nodes.json"
PUSH=0
while [ "$#" -gt 0 ]; do
  case "$1" in
    --out)
      [ "$#" -ge 2 ] || { echo "--out 需要路径" >&2; exit 2; }
      OUT="$2"
      shift 2
      ;;
    --push) PUSH=1; shift ;;
    -h|--help) sed -n '2,3p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "未知参数: $1" >&2; exit 2 ;;
  esac
done
if ! command -v curl >/dev/null 2>&1; then
  echo "缺少 curl，无法拉取目录" >&2
  exit 1
fi
TMP="$(mktemp)"
trap 'rm -f "$TMP"' EXIT
echo "==> 从种子 $SEED 拉取节点目录..."
curl -fsS -m 90 --socks5-hostname "$SOCKS_HOST:$SOCKS_PORT" \
  "http://$SEED/federation/nodes" -o "$TMP"
python3 - "$TMP" "$OUT" <<'PY'
import json, os, sys, time
src, out = sys.argv[1], sys.argv[2]
try:
    d = json.load(open(src, encoding="utf-8"))
except Exception as e:
    print("目录 JSON 解析失败:", e, file=sys.stderr)
    sys.exit(1)
if not isinstance(d, dict) or d.get("kind") != "directory" or not isinstance(d.get("nodes"), list):
    print("目录响应格式不对", file=sys.stderr)
    sys.exit(1)
nodes = []
for n in d["nodes"]:
    if not isinstance(n, dict):
        continue
    onion = (n.get("onion") or "").strip().lower()
    if not onion.endswith(".onion"):
        continue
    item = {
        "name": (n.get("name") or n.get("domain") or onion)[:60],
        "domain": (n.get("domain") or "").strip().lower(),
        "onion": onion,
        "key_id": n.get("key_id") or "",
        "fed_key": n.get("fed_key") or "",
        "smtp_port": int(n.get("smtp_port") or 25),
        "policy": n.get("policy") if n.get("policy") in ("open", "allowlist") else "open",
        "verified_at": n.get("verified_at") or 0,
        "status": n.get("status") or "ok",
    }
    if n.get("seed"):
        item["seed"] = True
    if n.get("domain_conflict"):
        item["domain_conflict"] = True
    if n.get("exception"):
        item["exception"] = True
    nodes.append(item)


def sig(data):
    """用于判断节点列表是否变化的稳定签名（忽略更新时间等易变字段）。"""
    items = []
    for n in data.get("nodes") or []:
        if not isinstance(n, dict):
            continue
        items.append({
            "name": n.get("name") or "",
            "domain": n.get("domain") or "",
            "onion": (n.get("onion") or "").lower(),
            "key_id": n.get("key_id") or "",
            "fed_key": n.get("fed_key") or "",
            "smtp_port": int(n.get("smtp_port") or 25),
            "policy": n.get("policy") or "open",
            "status": n.get("status") or "ok",
            "seed": bool(n.get("seed")),
            "domain_conflict": bool(n.get("domain_conflict")),
            "exception": bool(n.get("exception")),
        })
    items.sort(key=lambda x: (not x["seed"], x["domain"], x["onion"]))
    return {"seed": (data.get("seed") or "").lower(), "nodes": items}


old_data = None
if os.path.exists(out):
    try:
        old_data = json.load(open(out, encoding="utf-8"))
    except Exception:
        old_data = None
data = {
    "protocol": "onionpost-federation",
    "version": 1,
    "kind": "directory",
    "seed": (d.get("seed") or "").strip().lower(),
    "updated": d.get("updated") or time.time(),
    "nodes": nodes,
}
if old_data is not None and sig(old_data) == sig(data):
    print(f"节点列表无变化（{len(nodes)} 个节点），保持 {out} 不变")
    sys.exit(0)
with open(out, "w", encoding="utf-8") as fh:
    json.dump(data, fh, ensure_ascii=False, indent=2)
    fh.write("\n")
print(f"已写入 {len(nodes)} 个节点 -> {out}")
PY
if [ "$OUT" = "$BASE/nodes.json" ] && [ -d "$BASE/site" ]; then
  cp "$OUT" "$BASE/site/nodes.json"
  if [ -f "$BASE/tools/build_site.py" ]; then
    python3 "$BASE/tools/build_site.py"
  fi
fi
if [ "$PUSH" = "1" ]; then
  cd "$BASE"
  if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    echo "当前目录不是 git 仓库，跳过推送" >&2
    exit 1
  fi
  git add nodes.json
  if [ -f site/nodes.json ]; then
    git add site/nodes.json
  fi
  if [ -f site/index.html ]; then
    git add site/index.html
  fi
  if [ -f site/index_en.html ]; then
    git add site/index_en.html
  fi
  if git diff --cached --quiet; then
    echo "nodes.json 无变化，无需提交"
  else
    git commit -m "Update federation directory mirror (nodes.json)"
    GIT_TERMINAL_PROMPT=0 git push
  fi
fi
