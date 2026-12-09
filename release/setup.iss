; Inno Setup script for the thin Pha Ngu installer (about 150 MB). Built by release\build.ps1.
; The installer carries only the app, backend\, FFmpeg and uv. PyTorch and the models are downloaded
; on first run by pha-ngu-setup.exe into %LOCALAPPDATA%\PhaNgu, so updates replace code only.

#ifndef Version
  #define Version "0.0.0"
#endif
#ifndef Stage
  #define Stage "..\target\stage"
#endif
#ifndef OutDir
  #define OutDir "..\target\installer"
#endif

[Setup]
AppId={{B6D1C9A2-5E4F-4C73-9A10-7F2E8D3B6C54}
AppName=Phá Ngữ
AppVersion={#Version}
AppPublisher=Phá Ngữ
DefaultDirName={localappdata}\Programs\PhaNgu
DefaultGroupName=Phá Ngữ
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
OutputDir={#OutDir}
OutputBaseFilename=PhaNgu-Setup-{#Version}
UninstallDisplayIcon={app}\pha-ngu.exe
LicenseFile={#Stage}\LICENSE
CloseApplications=yes
#ifexist "pha-ngu.ico"
SetupIconFile=pha-ngu.ico
#endif

[Languages]
#ifexist "compiler:Languages\Vietnamese.isl"
Name: "vietnamese"; MessagesFile: "compiler:Languages\Vietnamese.isl"
#endif
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "{#Stage}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\Phá Ngữ"; Filename: "{app}\pha-ngu.exe"
Name: "{autodesktop}\Phá Ngữ"; Filename: "{app}\pha-ngu.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Tạo biểu tượng ngoài màn hình nền"; Flags: unchecked

[Run]
Filename: "{app}\pha-ngu.exe"; Description: "Mở Phá Ngữ (lần đầu sẽ tải PyTorch và model, khoảng 11 GB)"; Flags: nowait postinstall skipifsilent

[Code]
// Uninstall keeps the data (history, API key, about 8 GB of models) unless the user chooses to remove it.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Data: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    Data := ExpandConstant('{localappdata}\PhaNgu');
    if DirExists(Data) then
      if MsgBox('Xóa luôn dữ liệu của Phá Ngữ (lịch sử, API key, model đã tải, khoảng 8 GB) trong ' + Data + '?',
                mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(Data, True, True, True);
  end;
end;
