# TVBox py 在线源

基于 GitHub 托管的 TVBox / 影视仓 / FongMi / LookPro Python  spider 源，共 **276 个**，按分类整理。订阅地址固定，客户端导入一次即可，以后增删源无需改客户端。

## 一、导入地址（在客户端里填这个）

> 仓库名以实际为准，下方默认 `zc1230/tvbox-py`、`main` 分支。

| 线路 | 地址 | 说明 |
|------|------|------|
| **主线路（推荐）** | `https://cdn.jsdelivr.net/gh/zc1230/tvbox-py@main/tvbox.json` | jsDelivr CDN，国内通常较快 |
| 备用 1 | `https://raw.githubusercontent.com/zc1230/tvbox-py/main/tvbox.json` | GitHub 官方直链 |
| 备用 2 | `https://gh-proxy.com/https://raw.githubusercontent.com/zc1230/tvbox-py/main/tvbox.json` | 反代，raw 不通时可用 |

> 三个文件内容相同，只是 CDN 不同，任选其一导入。若某条线路失效，换另一条即可。

**导入步骤**（以影视仓 / TVBox 为例）：
1. 打开 App → 设置 / 配置 → 远程配置 / 配置地址
2. 粘贴上面任一地址，保存
3. 返回首页，等待源列表加载完成
4. 若首页无内容，换备用线路重试；分类有了但搜索为空，说明个别源失效，属正常现象

> 注意：含 `ᵀ⁴` 标记的源为 T4 契约（Jython 2.7 环境）。部分客户端需要内置 py 引擎才能加载 `.py` 源；若某源无法解析，多为客户端缺少对应 py 运行环境，并非源文件问题。

## 二、目录结构

```
tvbox-py/
├── tvbox.json          # 订阅配置（主线路 raw）
├── tvbox_cdn.json      # 订阅配置（jsDelivr CDN）
├── tvbox_proxy.json    # 订阅配置（gh-proxy 反代）
├── config/             # 同上三份配置的副本
├── sources/            # py 源文件（唯一真相源）
│   ├── 18+/
│   ├── 影视/
│   ├── 未命名/
│   ├── 直播/
│   └── 短剧/
├── scripts/
│   └── sync.py         # 一键同步工具
├── .env.example        # 令牌配置模板
└── README.md
```

源数量分布：影视 115、短剧 13、直播 8、网盘 8、18+ 127、未命名 5。

## 三、频繁增删源（重点）

设计原则：**本地 `sources/` 目录是唯一真相源**。你在本地增删 py 文件后，运行一条命令，脚本会自动对比 GitHub 上的差异，增量推送（新增 / 更新 / 删除），并**自动重建订阅配置**。客户端地址不用动，刷新即可看到最新源列表。

### 1. 首次配置（只需一次）

```bash
# 安装依赖
pip install requests

# 复制配置模板并填入 GitHub 令牌
cp .env.example .env
# 编辑 .env，填入 GITHUB_TOKEN（需要 repo 写权限，见下）
```

### 2. 日常增删源（已配置自动同步）

```bash
# 只需在本地操作 sources/ 目录：
#   增加源：把 .py 文件放到 sources/ 对应分类目录
#   删除源：从 sources/ 里删掉对应 .py 文件
#   改源：直接修改 .py 文件内容
# 不用手动推送——定时任务每 30 分钟自动检测并同步。
```

**自动同步**：已配置定时任务，每 30 分钟（整点/半点）运行 `scripts/auto_sync.py`。它比对本地 `sources/` 目录指纹，有变化才触发推送，无变化时零操作。你改完文件后最多等 30 分钟即自动上线。

**立即同步**（不想等）：手动运行

```bash
python scripts/sync.py sync
```

两种方式背后的脚本都会：
- 扫描 `sources/` 下所有 `.py`
- 重新生成三份订阅配置（`tvbox*.json`）
- 对比远程，只提交有变化的文件（含删除）
- 一次原子 commit 推到 GitHub

> 注意：GitHub raw / CDN 有缓存，推送后订阅地址可能需几分钟才刷新到最新内容。Git 仓库本身是立即生效的。

### 3. 辅助命令

```bash
python scripts/sync.py build    # 只在本地生成配置，不推送
python scripts/sync.py status   # 只对比本地与远程差异，不推送
```

### 关于 GITHUB_TOKEN

需要一个有 `repo` 权限的 Personal Access Token（Classic）：
1. GitHub → 头像 → Settings → Developer settings → Personal access tokens → Tokens (classic)
2. Generate new token → 勾选 `repo`（完整仓库权限）
3. 生成后复制填入 `.env` 的 `GITHUB_TOKEN=`

> Fine-grained token 也可，需授予该仓库 Contents 的读写权限。

## 四、注意事项

- 本仓库为**公开**仓库（在线源必须公开，raw 地址才能被客户端访问），请勿放入隐私或敏感信息。
- 部分源指向成人站点（18+ 分类），请自行评估合规性与使用环境。
- 源的可用性随目标站点变化，失效源可随时从 `sources/` 删除后同步。
