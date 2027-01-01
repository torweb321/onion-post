(() => {
  "use strict";

  const I18N = {
    zh: {
      "meta.title": "洋葱驿站 Onion Post — 旧手机也能跑的联邦匿名邮件",
      "meta.desc": "洋葱驿站 Onion Post 是自托管的 Tor v3 匿名邮件系统，支持联邦收发、种子目录、OpenPGP，可在任意 Linux / Unix 系统（含 Termux）一键安装。",
      "a11y.skip": "跳到主要内容",
      "brand.name": "洋葱驿站",
      "brand.sub": "匿名联邦邮局",
      "nav.menu": "菜单",
      "nav.main": "主导航",
      "nav.features": "功能",
      "nav.how": "原理",
      "nav.install": "安装",
      "nav.nodes": "节点",
      "nav.community": "社区",
      "nav.donate": "捐赠",
      "nav.docs": "文档",
      "nav.security": "安全",
      "nav.github": "GitHub",
      "nav.login": "登录",
      "nav.register": "注册",
      "hero.badge": "Tor v3 · 联邦协议 v1 · 自托管",
      "hero.title1": "把旧手机变成一座",
      "hero.title2": "匿名邮局",
      "hero.lede": "洋葱驿站（Onion Post）是自托管的 Tor v3 匿名邮件系统：跑在旧安卓手机的 Termux 或任意 Linux / Unix 设备上，不需要公网 IP、域名或第三方 Python 依赖，支持多节点联邦收发与种子目录自动发现。",
      "hero.cta.install": "开始安装",
      "hero.cta.github": "查看 GitHub",
      "hero.login": "登录邮箱",
      "hero.register": "注册账号",
      "hero.note": "MIT 开源 · 无需公网 IP · 旧手机无需 root",
      "install.copy": "复制",
      "install.copied": "已复制",
      "install.copy_failed": "复制失败",
      "stats.nodes": "公开目录节点",
      "stats.protocol": "联邦协议版本",
      "stats.deps": "Python 第三方依赖",
      "stats.mobile": "旧手机运行方式",
      "features.eyebrow": "能力",
      "features.title": "一座邮局，完整能力",
      "features.lede": "从匿名注册到跨节点投递，全部跑在自己的设备上。",
      "f1.title": "匿名隐藏服务",
      "f1.desc": "Tor v3 隐藏服务，无需公网 IP、域名或端口映射；用户不需要邮箱或手机号。",
      "f2.title": "联邦协议 v1",
      "f2.desc": "Ed25519 节点签名、发现文档、入站验签、幂等去重、限速与 open / allowlist 策略。",
      "f3.title": "种子目录自动发现",
      "f3.desc": "新节点自动上报，其他节点自动同步已校验节点；支持用节点私钥签名下架。",
      "f4.title": "完整邮件协议",
      "f4.desc": "Web 邮箱 + SMTP / POP3 / IMAP，支持附件、配额、草稿、搜索、归档和垃圾箱，可接 Thunderbird。",
      "f5.title": "OpenPGP 端到端加密",
      "f5.desc": "浏览器内生成或导入密钥；私钥只留在本地，公钥可跨联邦节点查询。",
      "f6.title": "旧手机一键安装",
      "f6.desc": "Termux 无 root 运行；支持 Snowflake 直连或局域网网桥，自动配置 Tor、看门狗与开机自启。",
      "f7.title": "Web 管理后台",
      "f7.desc": "用户与配额、投递队列、联邦节点、种子目录、日志、统计和注册开关，全部在 /admin 完成。",
      "f8.title": "接入与运维工具",
      "f8.desc": "为已有洋葱邮局提供纯标准库联邦适配器；备份、恢复和一键卸载保留源码与密钥。",
      "how.eyebrow": "工作方式",
      "how.title": "联邦邮件怎么走",
      "how.lede": "每座邮局都有自己的洋葱地址和节点密钥，通过种子目录互相发现，然后经 Tor 直接投递。",
      "how.s1.title": "生成身份",
      "how.s1.desc": "安装时生成 .onion 隐藏服务密钥和 Ed25519 节点密钥；邮件后缀与洋葱地址安装后锁定。",
      "how.s2.title": "上报目录",
      "how.s2.desc": "节点把发现文档上报种子目录；其他节点同步目录并校验每个节点的签名与域名。",
      "how.s3.title": "签名投递",
      "how.s3.desc": "外发邮件经 Tor SMTP 直连对方节点，带节点签名头；入站验签、去重，失败自动重试并生成 DSN。",
      "how.s4.title": "扩展接入",
      "how.s4.desc": "已有洋葱邮局可通过 tools/onionpost-adapter/ 接入联邦，无需替换原来的 MTA。",
      "install.eyebrow": "开始使用",
      "install.title": "三步拥有自己的邮局",
      "install.lede": "只要系统是 Linux 或 Unix 即可：任意 Linux 发行版、macOS、旧安卓手机 Termux（无需 root）；Windows 可通过 WSL。先准备 bash、python3、tor、curl。",
      "install.step1.title": "1. 获取项目文件",
      "install.step1.desc": "安装脚本不会自动下载仓库，先把整个项目目录放到手机或电脑上（不要只复制 install.sh）。",
      "install.step2.title": "2. 运行安装脚本",
      "install.step2.desc": "每个节点需使用唯一的邮件域名后缀（安装脚本会随机生成默认值），再设置显示名、管理员密码和 Tor 接入方式；脚本会生成密钥、配置、启动服务并上报目录。",
      "install.step3.title": "3. 打开邮箱",
      "install.step3.desc": "本地访问 http://127.0.0.1:8100，或通过 Tor 打开你的 .onion 地址；管理员可在 /admin 管理用户、队列和联邦节点。",
      "install.note.title": "关于 ADB 和 USB 调试",
      "install.note.text": "直接在 Termux 安装不需要 ADB、USB 线或 USB 调试。只有用电脑辅助推送/更新，或使用局域网网桥模式时，才需要 USB + ADB + USB 调试（网桥模式还需要 adb reverse tcp:9001 tcp:9001）。",
      "install.bg.title": "手机后台设置（防止节点被系统杀掉）",
      "install.bg.text": "在安卓手机上用 Termux 长期运行节点时，请关闭 Termux 的电池优化并允许后台活动；允许自启动、关联启动、后台运行（不同品牌名称不同）；在最近任务里锁定 Termux；关闭省电模式、超级省电和深度睡眠，长期做节点建议保持充电；允许 Wi-Fi/移动网络后台联网。start.sh 已自动执行 termux-wake-lock；需要重启后自动恢复可安装并打开一次 Termux:Boot。",
      "install.tabs.clone": "Termux 克隆",
      "install.tabs.zip": "下载 ZIP",
      "install.tabs.adb": "ADB 推送",
      "install.clone.hint": "推荐方式：手机能联网时直接在 Termux 里克隆并运行。",
      "install.zip.hint": "手机浏览器下载 ZIP 时，先在 Termux 运行 termux-setup-storage，文件通常在 ~/storage/downloads/。",
      "install.adb.hint": "先在手机开发者选项打开 USB 调试，并在弹窗中允许电脑的 ADB 调试。",
      "install.docs": "查看完整安装说明",
      "nodes.eyebrow": "公共目录",
      "nodes.title": "当前公开节点",
      "nodes.lede": "以下节点来自仓库的 nodes.json 镜像；种子节点负责目录上报与同步。",
      "nodes.loading": "正在加载节点目录…",
      "nodes.json": "查看 nodes.json",
      "nodes.seed": "种子节点",
      "nodes.peer": "联邦节点",
      "nodes.conflict": "域名冲突",
      "nodes.exception": "例外",
      "nodes.exception_hint": "历史例外：与种子节点同域名",
      "nodes.status.ok": "在线",
      "nodes.status.other": "不可达",
      "nodes.copy": "复制洋葱地址",
      "nodes.copied": "已复制",
      "nodes.updated": "更新时间",
      "nodes.key": "公钥指纹",
      "nodes.policy": "策略",
      "nodes.policy.open": "开放",
      "nodes.policy.allowlist": "白名单",
      "nodes.onion": "洋葱地址",
      "nodes.empty": "目录中还没有节点",
      "nodes.error": "节点目录暂时无法加载，可直接查看 nodes.json。",
      "community.eyebrow": "社区",
      "community.title": "加入 Onion Post 社区",
      "community.lede": "在 SimpleX 上关注项目更新、反馈问题或直接联系管理员；SimpleX 不需要手机号、邮箱或用户 ID。",
      "community.group": "SimpleX 群组",
      "community.contact": "SimpleX 联系管理员",
      "community.issues": "GitHub Issues",
      "community.note": "需要先安装 SimpleX Chat：群组链接用于加入公开群组，联系人链接用于私信管理员。",
      "donate.eyebrow": "支持项目",
      "donate.title": "支持 Onion Post",
      "donate.lede": "Onion Post 是开源项目，捐赠用于支持节点托管、开发与维护。捐赠完全自愿，不提供付费服务或优先支持。",
      "donate.xmr.title": "Monero (XMR)",
      "donate.xmr.desc": "隐私优先，推荐使用。",
      "donate.btc.title": "Bitcoin (BTC)",
      "donate.btc.desc": "链上公开可查。",
      "donate.copy": "复制地址",
      "donate.note": "请只发送到上面显示的地址，发送前请核对完整地址。本页面不加载任何第三方捐赠脚本或追踪代码。",
      "docs.eyebrow": "文档",
      "docs.title": "安装、协议与接入文档",
      "docs.lede": "所有文档都在仓库里，和代码一起维护。",
      "docs.readme.zh": "中文使用说明",
      "docs.readme.desc": "安装、配置、日常命令与安全说明。",
      "docs.readme.en": "English README",
      "docs.fed.zh": "联邦协议 v1（中文）",
      "docs.fed.desc": "签名、发现文档、种子目录与下架协议规范。",
      "docs.fed.en": "Federation Protocol v1 (English)",
      "docs.adapter.zh": "适配器说明（中文）",
      "docs.adapter.desc": "让已有洋葱邮局接入联邦的纯标准库适配器。",
      "docs.adapter.en": "Adapter guide (English)",
      "security.eyebrow": "隐私与安全",
      "security.title": "匿名，但不神秘",
      "security.lede": "了解它保护什么、不保护什么，比一句“端到端加密”更重要。",
      "security.p1": "不需要邮箱或手机号；服务端不保存用户 IP。",
      "security.p2": "OpenPGP 私钥只保存在浏览器本地，服务端只保存公钥。",
      "security.p3": "联邦入站邮件必须通过节点 Ed25519 验签，防止伪造来源。",
      "security.p4": "管理后台校验管理员会话与 CSRF；禁用账号会立即作废旧会话并阻止协议登录。",
      "security.p5": "数据、密钥和备份都在自己的设备上，可随时导出、备份或卸载。",
      "security.note.title": "请记住",
      "security.note.text": "Tor 隐藏传输链路，OpenPGP 保护正文；节点运营者仍能看到邮件的发件人、收件人、主题和时间等元数据，请根据威胁模型使用。",
      "cta.title": "把一座邮局装进口袋",
      "cta.lede": "从一台旧手机开始，加入联邦洋葱邮件网络。",
      "cta.install": "开始安装",
      "cta.github": "GitHub 仓库",
      "footer.tagline": "自托管 Tor v3 匿名邮件 · 联邦协议 · 种子目录",
      "footer.docs": "文档",
      "footer.community": "社区",
      "footer.donate": "捐赠",
      "footer.note": "没有追踪脚本，没有外部字体，没有 Cookie。"
    },
    en: {
      "meta.title": "Onion Post — Federated anonymous mail on an old phone",
      "meta.desc": "Onion Post is a self-hosted Tor v3 anonymous mail system with federation, seed-directory discovery and OpenPGP, with a one-click installer for any Linux / Unix system including Termux.",
      "a11y.skip": "Skip to main content",
      "brand.name": "Onion Post",
      "brand.sub": "Federated onion mail",
      "nav.menu": "Menu",
      "nav.main": "Main navigation",
      "nav.features": "Features",
      "nav.how": "How it works",
      "nav.install": "Install",
      "nav.nodes": "Nodes",
      "nav.community": "Community",
      "nav.donate": "Donate",
      "nav.docs": "Docs",
      "nav.security": "Security",
      "nav.github": "GitHub",
      "nav.login": "Log in",
      "nav.register": "Register",
      "hero.badge": "Tor v3 · Federation v1 · Self-hosted",
      "hero.title1": "Turn an old phone into an",
      "hero.title2": "anonymous post office",
      "hero.lede": "Onion Post is a self-hosted Tor v3 anonymous mail system: run it on an old Android phone with Termux or any Linux / Unix machine, with no public IP, domain or third-party Python dependencies, plus federated delivery and automatic seed-directory discovery.",
      "hero.cta.install": "Get started",
      "hero.cta.github": "View on GitHub",
      "hero.login": "Log in to mailbox",
      "hero.register": "Create account",
      "hero.note": "MIT licensed · No public IP · No root needed on old phones",
      "install.copy": "Copy",
      "install.copied": "Copied",
      "install.copy_failed": "Copy failed",
      "stats.nodes": "Public directory nodes",
      "stats.protocol": "Federation protocol",
      "stats.deps": "Third-party Python deps",
      "stats.mobile": "Old-phone runtime",
      "features.eyebrow": "Capabilities",
      "features.title": "A complete post office",
      "features.lede": "From anonymous sign-up to cross-node delivery, everything runs on your own device.",
      "f1.title": "Anonymous onion service",
      "f1.desc": "Tor v3 hidden service with no public IP, domain or port forwarding; users need no email address or phone number.",
      "f2.title": "Federation protocol v1",
      "f2.desc": "Ed25519 node signatures, discovery documents, inbound verification, idempotent dedupe, rate limits and open / allowlist policy.",
      "f3.title": "Seed directory discovery",
      "f3.desc": "New nodes announce themselves, peers sync verified nodes automatically, and signed delisting removes a node cleanly.",
      "f4.title": "Full mail stack",
      "f4.desc": "Webmail plus SMTP / POP3 / IMAP with attachments, quotas, drafts, search, archive and trash — works with Thunderbird.",
      "f5.title": "OpenPGP end-to-end encryption",
      "f5.desc": "Generate or import keys in the browser; the private key stays local and public keys can be fetched across federated nodes.",
      "f6.title": "One-click old-phone install",
      "f6.desc": "Runs in Termux without root; choose Snowflake or a LAN bridge, with automatic Tor, watchdog and boot setup.",
      "f7.title": "Web admin panel",
      "f7.desc": "Users and quotas, delivery queue, peers, seed registry, logs, stats and registration toggle — all in /admin.",
      "f8.title": "Adapter and operations",
      "f8.desc": "A pure-stdlib federation adapter for existing onion mail servers, plus backup, restore and one-click uninstall that keeps source and keys.",
      "how.eyebrow": "How it works",
      "how.title": "How federated delivery works",
      "how.lede": "Every post office has its own onion address and node key, discovers peers through the seed directory, then delivers directly over Tor.",
      "how.s1.title": "Create identity",
      "how.s1.desc": "Install generates the .onion hidden-service keys and Ed25519 node key; the mail suffix and onion address lock after setup.",
      "how.s2.title": "Announce to directory",
      "how.s2.desc": "The node announces its discovery document to the seed directory; other nodes sync and verify each node's signature and domain.",
      "how.s3.title": "Signed delivery",
      "how.s3.desc": "Outbound mail goes over Tor SMTP to the peer with node signature headers; inbound mail is verified and deduped, with retries and DSN bounces.",
      "how.s4.title": "Extend your own",
      "how.s4.desc": "Existing onion mail servers can join federation through tools/onionpost-adapter/ without replacing their MTA.",
      "install.eyebrow": "Get started",
      "install.title": "Your own post office in three steps",
      "install.lede": "Any Linux or Unix system works: any Linux distribution, macOS, or Termux on an old Android phone (no root); on Windows use WSL. You need bash, python3, tor and curl.",
      "install.step1.title": "1. Get the project files",
      "install.step1.desc": "The installer does not download the repo itself; put the whole project directory on the phone or computer first (do not copy only install.sh).",
      "install.step2.title": "2. Run the installer",
      "install.step2.desc": "Each node needs a unique mail domain suffix (the installer generates a random default); then set the display name, admin password and Tor mode. The script generates keys and config, starts services and announces to the directory.",
      "install.step3.title": "3. Open your mailbox",
      "install.step3.desc": "Open http://127.0.0.1:8100 locally or your .onion address over Tor; admins can manage users, the queue and peers at /admin.",
      "install.note.title": "About ADB and USB debugging",
      "install.note.text": "Installing directly in Termux needs no ADB, USB cable or USB debugging. USB, ADB and USB debugging are only needed for PC-assisted pushing/updating, or for LAN bridge mode (which also needs adb reverse tcp:9001 tcp:9001).",
      "install.bg.title": "Android background settings (keep the node alive)",
      "install.bg.text": "When running the node long-term in Termux on Android, disable battery optimization for Termux and allow background activity; allow autostart, related launch and background running (names vary by vendor); lock Termux in the recent-apps view; turn off power saving, ultra power saving and deep sleep, and keep the phone charging for long-term nodes; allow background Wi-Fi/mobile data. start.sh runs termux-wake-lock automatically; to recover after a reboot, install and open Termux:Boot once.",
      "install.tabs.clone": "Termux clone",
      "install.tabs.zip": "Download ZIP",
      "install.tabs.adb": "ADB push",
      "install.clone.hint": "Recommended: clone and run directly in Termux when the phone has internet access.",
      "install.zip.hint": "If you download the ZIP in the phone browser, run termux-setup-storage in Termux first; the file is usually under ~/storage/downloads/.",
      "install.adb.hint": "Enable USB debugging in Developer options first, then allow your PC's ADB key in the prompt.",
      "install.docs": "Read the full install guide",
      "nodes.eyebrow": "Public directory",
      "nodes.title": "Public nodes right now",
      "nodes.lede": "These nodes come from the repository's nodes.json mirror; the seed node handles directory announcements and sync.",
      "nodes.loading": "Loading node directory…",
      "nodes.json": "View nodes.json",
      "nodes.seed": "Seed node",
      "nodes.peer": "Peer node",
      "nodes.conflict": "Domain conflict",
      "nodes.exception": "Exception",
      "nodes.exception_hint": "Legacy exception: shares domain with seed",
      "nodes.status.ok": "Online",
      "nodes.status.other": "Unreachable",
      "nodes.copy": "Copy onion address",
      "nodes.copied": "Copied",
      "nodes.updated": "Updated",
      "nodes.key": "Key ID",
      "nodes.policy": "Policy",
      "nodes.policy.open": "Open",
      "nodes.policy.allowlist": "Allowlist",
      "nodes.onion": "Onion address",
      "nodes.empty": "No nodes in the directory yet",
      "nodes.error": "Could not load the node directory right now; view nodes.json directly.",
      "community.eyebrow": "Community",
      "community.title": "Join the Onion Post community",
      "community.lede": "Follow project updates, give feedback, or contact the maintainer on SimpleX; SimpleX needs no phone number, email address or user ID.",
      "community.group": "SimpleX group",
      "community.contact": "SimpleX contact",
      "community.issues": "GitHub Issues",
      "community.note": "Install SimpleX Chat first: the group link joins the public group, and the contact link starts a private chat with the maintainer.",
      "donate.eyebrow": "Support",
      "donate.title": "Support Onion Post",
      "donate.lede": "Onion Post is an open-source project; donations help cover node hosting, development and maintenance. Donations are voluntary and do not buy paid service or priority support.",
      "donate.xmr.title": "Monero (XMR)",
      "donate.xmr.desc": "Privacy-first and recommended.",
      "donate.btc.title": "Bitcoin (BTC)",
      "donate.btc.desc": "Publicly visible on-chain.",
      "donate.copy": "Copy address",
      "donate.note": "Only send to the addresses shown above and check the full address before sending. This page loads no third-party donation scripts or trackers.",
      "docs.eyebrow": "Documentation",
      "docs.title": "Install, protocol and integration docs",
      "docs.lede": "All docs live in the repository alongside the code.",
      "docs.readme.zh": "Chinese README",
      "docs.readme.desc": "Install, configuration, daily commands and security notes.",
      "docs.readme.en": "English README",
      "docs.fed.zh": "Federation Protocol v1 (Chinese)",
      "docs.fed.desc": "Specification for signatures, discovery documents, seed directory and delisting.",
      "docs.fed.en": "Federation Protocol v1 (English)",
      "docs.adapter.zh": "Adapter guide (Chinese)",
      "docs.adapter.desc": "A pure-stdlib adapter that adds federation to an existing onion mail server.",
      "docs.adapter.en": "Adapter guide (English)",
      "security.eyebrow": "Privacy and security",
      "security.title": "Anonymous, not mysterious",
      "security.lede": "Knowing what it protects — and what it does not — matters more than an \"end-to-end encrypted\" badge.",
      "security.p1": "No email address or phone number required; the server does not store user IPs.",
      "security.p2": "OpenPGP private keys stay in the browser; the server stores only public keys.",
      "security.p3": "Federated inbound mail must pass node Ed25519 signature verification, blocking forged origins.",
      "security.p4": "The admin panel enforces admin sessions and CSRF; disabling an account invalidates sessions and blocks protocol logins.",
      "security.p5": "Data, keys and backups stay on your own device; export, back up or uninstall at any time.",
      "security.note.title": "Keep in mind",
      "security.note.text": "Tor hides the transport path and OpenPGP protects message bodies; the node operator can still see metadata such as sender, recipient, subject and timestamps. Use it according to your threat model.",
      "cta.title": "Put a post office in your pocket",
      "cta.lede": "Start with an old phone and join the federated onion mail network.",
      "cta.install": "Get started",
      "cta.github": "GitHub repository",
      "footer.tagline": "Self-hosted Tor v3 anonymous mail · Federation · Seed directory",
      "footer.docs": "Docs",
      "footer.community": "Community",
      "footer.donate": "Donate",
      "footer.note": "No trackers, no external fonts, no cookies."
    }
  };

  const STORAGE_KEY = "onionpost_site_lang";
  let currentLang = "zh";
  let nodeData = null;
  let nodeError = false;

  const $ = (sel) => document.querySelector(sel);
  const t = (key) => {
    const dict = I18N[currentLang] || I18N.zh;
    return dict[key] ?? I18N.zh[key] ?? key;
  };

  function detectLang() {
    try {
      const q = new URLSearchParams(window.location.search).get("lang");
      if (q === "zh" || q === "en") return q;
    } catch (e) {}
    if (document.documentElement.dataset.lang === "en") return "en";
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved === "zh" || saved === "en") return saved;
    } catch (e) {}
    return (navigator.language || "").toLowerCase().startsWith("zh") ? "zh" : "en";
  }

  function applyLang(lang) {
    currentLang = lang === "en" ? "en" : "zh";
    const html = document.documentElement;
    html.lang = currentLang === "zh" ? "zh-CN" : "en";
    html.dataset.lang = currentLang;
    document.title = t("meta.title");
    const desc = $('meta[name="description"]');
    if (desc) desc.setAttribute("content", t("meta.desc"));
    const ogTitle = $('meta[property="og:title"]');
    if (ogTitle) ogTitle.setAttribute("content", t("meta.title"));
    const ogDesc = $('meta[property="og:description"]');
    if (ogDesc) ogDesc.setAttribute("content", t("meta.desc"));
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      el.textContent = t(el.dataset.i18n);
    });
    document.querySelectorAll("[data-i18n-aria]").forEach((el) => {
      el.setAttribute("aria-label", t(el.dataset.i18nAria));
    });
    const langBtn = $("#lang-btn");
    if (langBtn) {
      langBtn.textContent = currentLang === "zh" ? "EN" : "中文";
      langBtn.setAttribute("aria-label", currentLang === "zh" ? "Switch to English" : "切换到中文");
      langBtn.setAttribute("href", currentLang === "zh" ? "index_en.html" : "index.html");
    }
    const guide = $("#install-guide-link");
    if (guide) {
      guide.href = currentLang === "zh"
        ? "https://github.com/torweb321/onion-post/blob/main/README_zh.md"
        : "https://github.com/torweb321/onion-post/blob/main/README.md";
    }
    const footerDocs = $("#footer-docs-link");
    if (footerDocs) {
      footerDocs.href = currentLang === "zh"
        ? "https://github.com/torweb321/onion-post/blob/main/README_zh.md"
        : "https://github.com/torweb321/onion-post/blob/main/README.md";
    }
    renderNodes();
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function addRow(rows, label, value) {
    rows.appendChild(el("span", "node-k", label));
    rows.appendChild(el("span", "node-v", value));
  }

  function nodeCard(n) {
    const card = el("article", "node-card");
    const head = el("div", "node-head");
    const title = el("div", "node-title");
    title.appendChild(el("strong", "", n.name || n.domain || "node"));
    if (n.domain) title.appendChild(el("span", "node-domain", "@" + n.domain));
    head.appendChild(title);

    const badges = el("div", "node-badges");
    const role = el("span", "node-badge " + (n.seed ? "seed" : "peer"));
    role.textContent = n.seed ? t("nodes.seed") : t("nodes.peer");
    badges.appendChild(role);
    if (n.exception) {
      const exc = el("span", "node-badge exception", t("nodes.exception"));
      exc.title = t("nodes.exception_hint");
      badges.appendChild(exc);
    } else if (n.domain_conflict) {
      badges.appendChild(el("span", "node-badge warn", t("nodes.conflict")));
    }
    const online = !n.status || n.status === "ok";
    const status = el("span", "node-badge");
    const dot = el("span", "status-dot" + (online ? "" : " offline"));
    status.appendChild(dot);
    status.appendChild(document.createTextNode(online ? t("nodes.status.ok") : t("nodes.status.other")));
    badges.appendChild(status);
    head.appendChild(badges);
    card.appendChild(head);

    const rows = el("div", "node-rows");
    addRow(rows, t("nodes.onion"), n.onion || "—");
    if (n.key_id) addRow(rows, t("nodes.key"), n.key_id);
    if (n.smtp_port) addRow(rows, "SMTP", String(n.smtp_port));
    if (n.policy) addRow(rows, t("nodes.policy"), n.policy === "allowlist" ? t("nodes.policy.allowlist") : t("nodes.policy.open"));
    card.appendChild(rows);

    if (n.onion) {
      const actions = el("div", "node-actions");
      const btn = el("button", "copy-btn");
      btn.type = "button";
      btn.dataset.copyText = n.onion;
      const label = el("span", "", t("nodes.copy"));
      label.dataset.i18n = "nodes.copy";
      btn.appendChild(label);
      actions.appendChild(btn);
      card.appendChild(actions);
    }
    return card;
  }

  function renderNodes() {
    const grid = $("#nodes-grid");
    if (!grid) return;
    if (nodeError) {
      grid.textContent = "";
      grid.appendChild(el("p", "nodes-status", t("nodes.error")));
      return;
    }
    if (!nodeData) {
      grid.textContent = "";
      grid.appendChild(el("p", "nodes-status", t("nodes.loading")));
      return;
    }
    const nodes = Array.isArray(nodeData.nodes) ? nodeData.nodes : [];
    grid.textContent = "";
    if (!nodes.length) {
      grid.appendChild(el("p", "nodes-status", t("nodes.empty")));
    } else {
      const frag = document.createDocumentFragment();
      nodes.forEach((n) => frag.appendChild(nodeCard(n)));
      grid.appendChild(frag);
    }
    const stat = $("#stat-nodes");
    if (stat) stat.textContent = String(nodes.length);
    const updated = $("#nodes-updated");
    if (updated) {
      if (nodeData.updated) {
        const dt = new Date(nodeData.updated * 1000);
        const locale = currentLang === "zh" ? "zh-CN" : "en-US";
        let when = "";
        try {
          when = dt.toLocaleString(locale, { year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
        } catch (e) {
          when = dt.toISOString();
        }
        updated.textContent = t("nodes.updated") + " · " + when;
      } else {
        updated.textContent = "";
      }
    }
    const heroLines = $("#hero-node-lines");
    if (heroLines && nodes.length) {
      heroLines.textContent = "";
      nodes.slice(0, 3).forEach((n, i) => {
        if (i) heroLines.appendChild(document.createTextNode("\n"));
        const dot = el("span", n.status && n.status !== "ok" ? "c-bad" : "c-ok", "●");
        heroLines.appendChild(dot);
        heroLines.appendChild(document.createTextNode(" " + (n.domain || n.name || "node") + "  " + (n.seed ? "seed" : "peer") + "  " + (n.status || "ok")));
      });
    }
  }

  const SCRIPT_BASE = document.currentScript && document.currentScript.src
    ? new URL(".", document.currentScript.src)
    : new URL("./", location.href);

  async function loadNodes() {
    try {
      const res = await fetch(new URL("nodes.json", SCRIPT_BASE), { cache: "no-store" });
      if (!res.ok) throw new Error("HTTP " + res.status);
      nodeData = await res.json();
      nodeError = false;
    } catch (e) {
      nodeData = null;
      nodeError = true;
    }
    renderNodes();
  }

  async function copyText(text) {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
        return true;
      }
    } catch (e) {}
    try {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      const ok = document.execCommand("copy");
      document.body.removeChild(ta);
      return ok;
    } catch (e) {
      return false;
    }
  }

  function setupInteractions() {
    const langBtn = $("#lang-btn");
    if (langBtn) {
      langBtn.addEventListener("click", (e) => {
        e.preventDefault();
        const next = currentLang === "zh" ? "en" : "zh";
        try { localStorage.setItem(STORAGE_KEY, next); } catch (e) {}
        applyLang(next);
        try {
          const target = next === "zh" ? "index.html" : "index_en.html";
          if (location.pathname.split("/").pop() !== target) {
            history.replaceState(null, "", target + location.search + location.hash);
          }
        } catch (e) {}
      });
    }

    const navToggle = $("#nav-toggle");
    const navLinks = $("#nav-links");
    if (navToggle && navLinks) {
      const closeNav = () => {
        navLinks.classList.remove("open");
        navToggle.setAttribute("aria-expanded", "false");
      };
      navToggle.addEventListener("click", () => {
        const open = navLinks.classList.toggle("open");
        navToggle.setAttribute("aria-expanded", String(open));
      });
      navLinks.querySelectorAll("a").forEach((a) => a.addEventListener("click", closeNav));
      document.addEventListener("click", (e) => {
        if (!navLinks.classList.contains("open")) return;
        if (!navLinks.contains(e.target) && !navToggle.contains(e.target)) closeNav();
      });
      document.addEventListener("keydown", (e) => {
        if (e.key === "Escape") closeNav();
      });
    }

    document.querySelectorAll(".code-tab").forEach((btn) => {
      btn.addEventListener("click", () => {
        const tab = btn.dataset.tab;
        document.querySelectorAll(".code-tab").forEach((b) => {
          const on = b === btn;
          b.classList.toggle("active", on);
          b.setAttribute("aria-selected", String(on));
        });
        document.querySelectorAll(".code-panel").forEach((p) => {
          const on = p.dataset.panel === tab;
          p.hidden = !on;
          p.classList.toggle("active", on);
        });
      });
    });

    document.addEventListener("click", (e) => {
      const btn = e.target.closest(".copy-btn");
      if (!btn) return;
      let text = btn.dataset.copyText || "";
      if (!text && btn.dataset.copyTarget) {
        const target = document.querySelector(btn.dataset.copyTarget);
        text = target ? target.textContent : "";
      }
      if (!text) return;
      const label = btn.querySelector("[data-i18n]");
      copyText(text.trim()).then((ok) => {
        if (btn._copyTimer) clearTimeout(btn._copyTimer);
        btn.classList.toggle("copied", ok);
        if (label) {
          label.textContent = ok ? t("install.copied") : t("install.copy_failed");
        }
        btn._copyTimer = setTimeout(() => {
          btn.classList.remove("copied");
          if (label) label.textContent = t(label.dataset.i18n);
          else btn.textContent = t("install.copy");
        }, 1600);
      });
    });
  }

  setupInteractions();
  applyLang(detectLang());
  loadNodes();
})();
