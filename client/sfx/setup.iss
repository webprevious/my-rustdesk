; RustDesk 远程协助 —— 向导式安装包（Windows 7 / 10+ 二合一）
; 用 ISCC.exe 编译： ISCC.exe client\sfx\setup.iss
; 产物： dist\RustDesk-Setup.exe

#define HOST "111.228.54.106"
#define SKEY "ILOoo4oixP0L93k4jEKFnXvMsI6K+9NL1AArESkb5bU="
#define ALLOW_IDS "500841411,217154298,242858664,365879337,34219835,342370931,117678878,341157559,313484663,489824325,247555552,76141631,61741074,13570484,134222114,448199152,37465756,315784129"
#define RD_VERSION "1.5.5"

[Setup]
AppId={{3A9C4E21-7B5D-4F2A-9E1C-6D8B0A2F4C55}
AppName=RustDesk 远程协助
AppVersion={#RD_VERSION}
AppPublisher=IT 维护
VersionInfoDescription=RustDesk 远程协助安装包（自建服务器）
VersionInfoProductName=RustDesk 远程协助
VersionInfoVersion=1.5.5.0
DefaultDirName={autopf}\RustDesk
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=admin
OutputDir=..\..\dist
OutputBaseFilename=RustDesk-Setup
Compression=lzma2/ultra64
SolidCompression=yes
Uninstallable=no
CreateUninstallRegKey=no
WizardStyle=modern
ShowLanguageDialog=no
MinVersion=6.1

[Languages]
Name: "chinesesimp"; MessagesFile: "ChineseSimplified.isl"

[Messages]
chinesesimp.WelcomeLabel2=这将在您的电脑上安装 RustDesk 远程协助客户端，并自动连接到维护服务器。%n%n安装程序会自动选择适合您系统的版本：%n  • Windows 7 / 32 位系统 → 兼容版%n  • Windows 10 及以上 64 位 → 最新版%n%n建议关闭其他应用程序后再继续。
chinesesimp.FinishedLabelNoIcons=安装完成。RustDesk 已连接到维护服务器，您可以关闭本向导。

[Files]
Source: "rustdesk-{#RD_VERSION}-x86_64.exe"; DestName: "rd-modern.exe"; Flags: dontcopy
Source: "rustdesk-{#RD_VERSION}-x86-sciter.exe"; DestName: "rd-legacy.exe"; Flags: dontcopy

[Code]
const
  HOST = '{#HOST}';
  SKEY = '{#SKEY}';
  ALLOW_IDS = '{#ALLOW_IDS}';
  NL = #13#10;

{ Windows 10 及以上 且 64 位 → 新版；其余（Win7/8、32 位）→ sciter 兼容版 }
function IsModernClient: Boolean;
var
  Ver: TWindowsVersion;
begin
  GetWindowsVersionEx(Ver);
  Result := (Ver.Major >= 10) and IsWin64;
end;

function TomlContent: String;
begin
  Result :=
    'rendezvous_server = ''' + HOST + ':21116''' + NL +
    'nat_type = 1' + NL +
    'serial = 0' + NL + NL +
    '[options]' + NL +
    'custom-rendezvous-server = ''' + HOST + '''' + NL +
    'relay-server = ''' + HOST + '''' + NL +
    'key = ''' + SKEY + '''' + NL +
    'id-whitelist = ''' + ALLOW_IDS + '''' + NL;
end;

procedure WriteConfig(const Path: String);
begin
  ForceDirectories(ExtractFileDir(Path));
  SaveStringToFile(Path, TomlContent, False);
end;

{ 通用：对指定 toml 按"有则替换、无则插入 [options] 后"写入一个键；
  文件不存在则创建（只含 [options] 与该键） }
procedure UpsertOpt(const Path, KeyName, KeyVal: String);
var
  SL: TStringList;
  I, Idx: Integer;
  NewLine: String;
begin
  NewLine := KeyName + ' = ''' + KeyVal + '''';
  if not FileExists(Path) then
  begin
    ForceDirectories(ExtractFileDir(Path));
    SaveStringToFile(Path, '[options]' + NL + NewLine + NL, False);
    exit;
  end;
  SL := TStringList.Create;
  try
    SL.LoadFromFile(Path);
    Idx := -1;
    for I := 0 to SL.Count - 1 do
      if Pos(KeyName, Trim(SL[I])) = 1 then
      begin
        Idx := I;
        Break;
      end;
    if Idx >= 0 then
      SL[Idx] := NewLine
    else
    begin
      for I := 0 to SL.Count - 1 do
        if Trim(SL[I]) = '[options]' then
        begin
          Idx := I;
          Break;
        end;
      if Idx >= 0 then
        SL.Insert(Idx + 1, NewLine)
      else
        SL.Add(NewLine);
    end;
    SL.SaveToFile(Path);
  finally
    SL.Free;
  end;
end;

{ 主配置 RustDesk2.toml：老配置只更新 id-whitelist（保留本机 id 与密码）；
  没有配置（全新安装）才写完整文件 }
procedure UpdateConfigFile(const Path: String);
begin
  if not FileExists(Path) then
  begin
    WriteConfig(Path);
    exit;
  end;
  UpsertOpt(Path, 'id-whitelist', ALLOW_IDS);
end;

procedure WriteAllConfigs;
var
  UserCfgDir, SvcCfgDir: String;
begin
  UserCfgDir := ExpandConstant('{userappdata}\RustDesk\config');
  SvcCfgDir := 'C:\Windows\ServiceProfiles\LocalService\AppData\Roaming\RustDesk\config';
  { 主配置：服务器地址/密钥/白名单 }
  UpdateConfigFile(UserCfgDir + '\RustDesk2.toml');
  UpdateConfigFile(SvcCfgDir + '\RustDesk2.toml');
  { 打洞开关在 RustDesk_local.toml（本地选项文件） }
  UpsertOpt(UserCfgDir + '\RustDesk_local.toml', 'enable-udp-punch', 'Y');
  UpsertOpt(UserCfgDir + '\RustDesk_local.toml', 'enable-ipv6-punch', 'Y');
  UpsertOpt(SvcCfgDir + '\RustDesk_local.toml', 'enable-udp-punch', 'Y');
  UpsertOpt(SvcCfgDir + '\RustDesk_local.toml', 'enable-ipv6-punch', 'Y');
  { 画质默认在 RustDesk_default.toml（用户默认选项文件） }
  UpsertOpt(UserCfgDir + '\RustDesk_default.toml', 'image_quality', 'low');
  UpsertOpt(UserCfgDir + '\RustDesk_default.toml', 'view_style', 'adaptive');
  UpsertOpt(SvcCfgDir + '\RustDesk_default.toml', 'image_quality', 'low');
  UpsertOpt(SvcCfgDir + '\RustDesk_default.toml', 'view_style', 'adaptive');
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Payload, InstalledExe: String;
  ResultCode, I: Integer;
begin
  if CurStep = ssPostInstall then
  begin
    { 1. 按系统版本解出对应的官方客户端 }
    WizardForm.StatusLabel.Caption := '正在安装 RustDesk 客户端…';
    if IsModernClient then
      ExtractTemporaryFile('rd-modern.exe')
    else
      ExtractTemporaryFile('rd-legacy.exe');
    if IsModernClient then
      Payload := ExpandConstant('{tmp}\rd-modern.exe')
    else
      Payload := ExpandConstant('{tmp}\rd-legacy.exe');

    { 2. 静默安装官方客户端 }
    Exec(Payload, '--silent-install', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);

    { 3. 等待 rustdesk.exe 出现（最多 90 秒） }
    InstalledExe := '';
    for I := 1 to 90 do
    begin
      if FileExists('C:\Program Files\RustDesk\rustdesk.exe') then
      begin
        InstalledExe := 'C:\Program Files\RustDesk\rustdesk.exe';
        Break;
      end;
      if FileExists('C:\Program Files (x86)\RustDesk\rustdesk.exe') then
      begin
        InstalledExe := 'C:\Program Files (x86)\RustDesk\rustdesk.exe';
        Break;
      end;
      Sleep(1000);
    end;
    if InstalledExe = '' then
    begin
      MsgBox('未检测到已安装的 RustDesk 主程序，安装可能未完成。' + NL +
             '请重试，或联系维护人员。', mbError, MB_OK);
      Abort;
    end;

    { 4. 停服务、结束进程，写入服务器配置与白名单 }
    WizardForm.StatusLabel.Caption := '正在写入服务器配置…';
    Exec('sc.exe', 'stop RustDesk', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
    Exec('taskkill.exe', '/F /IM rustdesk.exe', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
    Sleep(2000);
    WriteAllConfigs;

    { 5. 让客户端也自己写一遍（双保险），然后再覆盖回我们的配置 }
    Exec(InstalledExe, '--config "host=' + HOST + ',key=' + SKEY + ',relay=' + HOST + ',"',
         '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
    WriteAllConfigs;

    { 6. 启动服务并打开客户端 }
    WizardForm.StatusLabel.Caption := '正在启动服务…';
    Exec('sc.exe', 'start RustDesk', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
    Exec(InstalledExe, '', '', SW_SHOWNORMAL, ewNoWait, ResultCode);
  end;
end;
