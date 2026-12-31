【在苹果电脑上打出安装包（只需做一次）】

1. 解压本压缩包，得到一个文件夹
2. 打开「终端」，输入 cd 加空格，把解压出来的 pkg 文件夹拖进终端窗口，回车
   （等价于：cd ~/Downloads/本压缩包解压目录/pkg）
3. 依次执行：
     chmod +x build_pkg.sh
     ./build_pkg.sh all
4. 完成后，在解压目录的根目录得到：
     RustDesk-macOS.pkg   ← 这就是最终安装包

这一个 pkg 含三个组件，安装时先识别芯片再识别系统版本自动勾选，不用再分包发给用户：
  · Apple 芯片 + macOS 12.3 及以上 → RustDesk 1.5.5（aarch64）
  · Apple 芯片 + macOS 低于 12.3  → RustDesk 1.5.5（x86_64 兼容版，需 Rosetta 2）
  · Intel + macOS 11.0 及以上     → RustDesk 1.5.5（x86_64）
  · Intel + 10.14 / 10.15         → RustDesk 1.1.9（老系统兼容版）
  · 识别芯片或系统版本异常时       → 弹窗提示，由用户在下一步列表中手动勾选 1 个版本

老版 1.1.9 注意（仅影响 10.14/10.15 机器）：
  · 连自建服务器、被远程控制：正常
  · 界面是旧版样式：正常
  · id-whitelist 白名单：1.1.9 不支持该选项，这些老机器上
    「仅限指定 ID 连入」不生效；其它 1.5.5 机器上的白名单不受影响
  · 无开机自启守护（无 service），用户登录后由 LaunchAgent 拉起

如仍需拆分包（一般不需要）：
  ./build_pkg.sh apple   → RustDesk-macOS-Apple.pkg
  ./build_pkg.sh intel   → RustDesk-macOS-Intel.pkg

【分发给最终用户】
推荐：直接双击 RustDesk-macOS.pkg，按向导输入开机密码即可。
注意：pkg 没有苹果开发者签名，若提示“来自身份不明的开发者”，
      右键点 pkg → 打开，即可继续。

ZIP + 「RustDesk安装.app」仍可作为备用分发方式。

为什么做不到「只拖 DMG 里的 RustDesk 就进服务器」？
- 苹果不允许普通拖放安装自动修改 root 后台服务、/var/root 下的配置。
- 官方 DMG 不会写入你的 111.228.54.106。
- 要做到真正意义上的 DMG 拖放即用，需要自行编译「定制客户端」
  （编译时写入服务器地址），那是另一条路线。

Install-RustDesk.command 与 Fix-RustDesk-Server.command 仍保留，
供高级用户或修复使用。
