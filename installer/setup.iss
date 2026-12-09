; 價格比對 安裝程式（Inno Setup 6）
#define AppVer GetEnv("APP_VERSION")
#if AppVer == ""
  #define AppVer "1.0.0"
#endif

[Setup]
AppId={{AE12ADEC-992F-47BB-9DD2-A7555DB9B3AF}
AppName=Price Compare
AppVersion={#AppVer}
AppPublisher=SQXSG
AppPublisherURL=https://sqxsg.github.io/price-compare/
DefaultDirName={localappdata}\Programs\PriceCompare
DefaultGroupName=Price Compare
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\out
OutputBaseFilename=PriceCompare-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupIconFile=..\app\icon.ico
ShowLanguageDialog=yes
UninstallDisplayName={cm:AppTitle}
UninstallDisplayIcon={app}\PriceCompare.exe
; 更新時程式還開著的話強制關閉（否則安裝程式會放棄安裝）
CloseApplications=force

[Languages]
Name: "zh_tw"; MessagesFile: "ChineseTraditional.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "vi"; MessagesFile: "Vietnamese.isl"

[CustomMessages]
zh_tw.AppTitle=價格比對
en.AppTitle=Price Compare
vi.AppTitle=So sánh giá
zh_tw.ExtFolderDesk=價格比對擴充
en.ExtFolderDesk=Price Compare Extension
vi.ExtFolderDesk=Tien ich So sanh gia
zh_tw.ExtFolder=瀏覽器擴充
en.ExtFolder=Browser extension
vi.ExtFolder=Tiện ích trình duyệt
zh_tw.ExtGuide=開啟瀏覽器擴充安裝教學
en.ExtGuide=Open the browser extension setup guide
vi.ExtGuide=Mở hướng dẫn cài tiện ích trình duyệt
zh_tw.Guide=使用說明
en.Guide=User guide
vi.Guide=Hướng dẫn

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\PriceCompare.exe"; DestDir: "{app}"; Flags: ignoreversion
; 擴充資料夾放在桌面，Chrome「載入未封裝項目」時最好找（解除安裝時會一起刪除）
Source: "..\extension\*"; DestDir: "{autodesktop}\{cm:ExtFolderDesk}"; Flags: ignoreversion recursesubdirs
Source: "..\使用說明.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autodesktop}\{cm:AppTitle}"; Filename: "{app}\PriceCompare.exe"; Tasks: desktopicon
Name: "{group}\{cm:AppTitle}"; Filename: "{app}\PriceCompare.exe"
Name: "{group}\{cm:ExtFolder}"; Filename: "{autodesktop}\{cm:ExtFolderDesk}"
Name: "{group}\{cm:Guide}"; Filename: "https://sqxsg.github.io/price-compare/"
Name: "{group}\{cm:UninstallProgram,{cm:AppTitle}}"; Filename: "{uninstallexe}"

[Registry]
; pricecompare:// 連結：瀏覽器擴充在程式沒開時用它自動開啟程式
Root: HKCU; Subkey: "Software\Classes\pricecompare"; ValueType: string; ValueName: ""; ValueData: "URL:Price Compare"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\pricecompare"; ValueType: string; ValueName: "URL Protocol"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\pricecompare\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\PriceCompare.exe,0"
Root: HKCU; Subkey: "Software\Classes\pricecompare\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\PriceCompare.exe"" ""%1"""

[Run]
Filename: "{app}\PriceCompare.exe"; Description: "{cm:LaunchProgram,{cm:AppTitle}}"; Flags: nowait postinstall skipifsilent
Filename: "https://sqxsg.github.io/price-compare/#extension"; Description: "{cm:ExtGuide}"; Flags: shellexec nowait postinstall skipifsilent unchecked
; 從程式裡「檢查更新」安裝時（/UPDATE=1），裝完自動重新打開程式
Filename: "{app}\PriceCompare.exe"; Flags: nowait; Check: IsUpdate

[InstallDelete]
; 舊版把擴充放在程式資料夾裡，改放桌面後刪掉舊的
Type: filesandordirs; Name: "{app}\extension"

[UninstallDelete]
Type: files; Name: "{app}\language.txt"
Type: files; Name: "{app}\extension_path.txt"
Type: dirifempty; Name: "{autodesktop}\{cm:ExtFolderDesk}"

[Code]
function IsUpdate: Boolean;
begin
  Result := ExpandConstant('{param:UPDATE|0}') = '1';
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Lines: TArrayOfString;
begin
  { 把安裝時選的語言告訴程式 }
  if CurStep = ssPostInstall then
  begin
    SaveStringToFile(ExpandConstant('{app}\language.txt'), ActiveLanguage, False);
    { 告訴程式擴充資料夾在哪裡（設定裡的「開啟擴充資料夾」會用到） }
    SetArrayLength(Lines, 1);
    Lines[0] := ExpandConstant('{autodesktop}\{cm:ExtFolderDesk}');
    SaveStringsToUTF8File(ExpandConstant('{app}\extension_path.txt'), Lines, False);
  end;
end;
