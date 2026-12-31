# RustDesk 自建服务器定制安装包（GitHub Actions 自动构建）

自动基于 RustDesk 官方客户端构建预配置自建服务器、公钥、白名单、打洞与默认画质的一键安装包：

- **Windows（Win7 / 8 / 10 / 11 二合一）**：`dist/RustDesk-Setup.exe`
  - Win10+ 64 位自动安装最新版（`x86_64`）
  - Win7 / Win8 / 32 位自动安装兼容版（`x86-sciter`）
- **macOS（三合一通用安装向导）**：`dist/RustDesk-macOS.pkg`
  - Apple 芯片 + macOS 12.3+ → 自动安装 `1.5.5 (aarch64)`
  - Apple 芯片（< 12.3）/ Intel + macOS 11.0+ → 自动安装 `1.5.5 (x86_64)`
  - Intel 老系统 10.14 / 10.15 → 自动安装兼容版 `1.1.9`

## 统一配置（改一处同步全平台）

所有服务器地址、公钥、白名单与版本号统一维护在 `client/config.json`：

```bash
# 修改 client/config.json 后，一键同步到 Windows/macOS 所有脚本与向导页面
python scripts/render_config.py
```

在 GitHub Actions 中也支持通过 **Repository Secrets / Variables** 覆盖（优先级高于 `client/config.json`）：

| 名称 | 类型 | 说明 |
| --- | --- | --- |
| `CNB_TOKEN` | Secret（**发布到 CNB 必填**） | 腾讯 CNB API Token |
| `CNB_REPO` | Secret（可选） | 默认 `xiaoguo2015/macos-download` |
| `DEPLOY_HOST` | Secret（自动更新首页必填） | 服务器 SSH 主机地址（如 `111.228.54.106`） |
| `DEPLOY_USER` | Secret（可选） | 服务器 SSH 用户名（默认 `root`） |
| `DEPLOY_PASSWORD` | Secret（自动更新首页必填） | 服务器 SSH 密码 |
| `DEPLOY_REMOTE_INDEX` | Secret（可选） | 远程首页路径（默认 `/opt/www/html/index.html`） |
| `DEPLOY_VERIFY_URL` | Secret（可选） | 上线后校验 URL（默认 `https://111.228.54.106/`） |
| `RUSTDESK_HOST` | Secret / Variable（可选） | 覆盖自建服务器地址 |
| `RUSTDESK_KEY` | Secret / Variable（可选） | 覆盖服务器公钥 |
| `RUSTDESK_ALLOW_IDS` | Secret / Variable（可选） | 覆盖白名单 ID（逗号分隔） |
| `RUSTDESK_VERSION` | Variable（可选） | 覆盖 RustDesk 主版本（默认 `1.5.5`） |
| `RUSTDESK_LEGACY_MAC_VERSION` | Variable（可选） | 覆盖 macOS 老系统兼容版（默认 `1.1.9`） |

## 云端自动打包与发布

项目已配置 `.github/workflows/release.yml`（构建时自动从 `rustdesk/rustdesk` 官方 Release 拉取基础安装包，仓库内不保存百兆级二进制）：

1. **自动发布**：推送 `v*` 标签（例如 `git tag v1.5.5 && git push origin v1.5.5`），自动并行构建 Windows `.exe` 与 macOS `.pkg`，并发布到 **GitHub Releases** 及 **CNB Releases**（`https://cnb.cool/xiaoguo2015/macos-download/-/releases`）。
2. **手动触发**：在 GitHub 仓库点击 **Actions → Build Windows & macOS Installers → Run workflow**，可按需选择 macOS runner 池，或填写 `release_tag` 直接发布/补传到指定 Release。

## 本机打包（可选）

```powershell
# 1. 同步统一配置
python scripts/render_config.py

# 2. 下载官方基础安装包（已存在则自动校验 SHA256 并跳过）
python scripts/download_official.py --target windows

# 3. 使用 Inno Setup 6 编译 Windows 安装包 -> dist/RustDesk-Setup.exe
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" client\sfx\setup.iss
```

在 macOS 上打包通用 `.pkg`：

```bash
python3 scripts/render_config.py
python3 scripts/download_official.py --target macos
OUTPUT_DIR="$(pwd)/dist" bash client/macos/pkg/build_pkg.sh all
```
