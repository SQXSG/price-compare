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
ShowLanguageDialog=yes
UninstallDisplayName={cm:AppTitle}
UninstallDisplayIcon={app}\PriceCompare.exe
CloseApplications=yes

[Languages]
Name: "zh_tw"; MessagesFile: "ChineseTraditional.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "vi"; MessagesFile: "Vietnamese.isl"

[CustomMessages]
zh_tw.AppTitle=價格比對
en.AppTitle=Price Compare
vi.AppTitle=So sánh giá
zh_tw.ExtFolder=瀏覽器擴充
en.ExtFolder=Browser extension
vi.ExtFolder=Tiện ích trình duyệt
zh_tw.Guide=使用說明
en.Guide=User guide
vi.Guide=Hướng dẫn

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\PriceCompare.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\extension\*"; DestDir: "{app}\extension"; Flags: ignoreversion recursesubdirs
Source: "..\使用說明.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autodesktop}\{cm:AppTitle}"; Filename: "{app}\PriceCompare.exe"; Tasks: desktopicon
Name: "{group}\{cm:AppTitle}"; Filename: "{app}\PriceCompare.exe"
Name: "{group}\{cm:ExtFolder}"; Filename: "{app}\extension"
Name: "{group}\{cm:Guide}"; Filename: "https://sqxsg.github.io/price-compare/"
Name: "{group}\{cm:UninstallProgram,{cm:AppTitle}}"; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\PriceCompare.exe"; Description: "{cm:LaunchProgram,{cm:AppTitle}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: files; Name: "{app}\language.txt"

[Code]
procedure CurStepChanged(CurStep: TSetupStep);
begin
  { 把安裝時選的語言告訴程式 }
  if CurStep = ssPostInstall then
    SaveStringToFile(ExpandConstant('{app}\language.txt'), ActiveLanguage, False);
end;
