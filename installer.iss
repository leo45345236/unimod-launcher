; Built by build.py, which passes AppVersion
#define AppName "Unimod Launcher"
[Setup]
AppId={{6E0B7C1E-3B0D-4B57-9C55-7E2B8B0E51A4}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=leo45345236
AppPublisherURL=https://github.com/leo45345236/unimod-launcher
VersionInfoVersion={#AppVersion}
DefaultDirName={autopf}\{#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
; The app started at the end would inherit this rule, and then it and the AI could not use folders that were moved to another drive.
; It protects installers with admin rights, which this one never has.
RedirectionGuard=no
MinVersion=10.0
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=LICENSE.md
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\Unimod Launcher.exe
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
AppMutex=UnimodLauncherRunning
OutputDir=dist
OutputBaseFilename=UnimodLauncher-Setup-{#AppVersion}
[Tasks]
Name: desktopicon; Description: "Put an icon on the desktop"
[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"
[Files]
Source: "dist\Unimod Launcher\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\Unimod Launcher.exe"; AppUserModelID: "Unimod.Launcher"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\Unimod Launcher.exe"; AppUserModelID: "Unimod.Launcher"; Tasks: desktopicon
[Run]
Filename: "{app}\Unimod Launcher.exe"; Description: "Open {#AppName}"; Flags: nowait postinstall skipifsilent
[Code]
// The launcher may be running without a window. Ask it to quit; if a job is running, it asks the user first.
procedure QuitLauncher;
var Window: HWND; Tries: Integer;
begin
  Window := FindWindowByClassName('UnimodLauncherTray');
  if Window = 0 then Exit;
  PostMessage(Window, $8003, 0, 0);
  for Tries := 1 to 100 do begin
    if not CheckForMutexes('UnimodLauncherRunning') then Exit;
    Sleep(100);
  end;
end;

function InitializeSetup: Boolean;
begin
  QuitLauncher;
  Result := True;
end;

function InitializeUninstall: Boolean;
begin
  QuitLauncher;
  Result := True;
end;

function HasDisabledMods(Folder: String): Boolean;
var Found: TFindRec;
begin
  Result := False;
  if FindFirst(Folder + '\disabled\*', Found) then
  try
    repeat
      if (Found.Name <> '.') and (Found.Name <> '..') then Result := True;
    until not FindNext(Found);
  finally
    FindClose(Found);
  end;
end;

procedure CurUninstallStepChanged(Step: TUninstallStep);
var Folder, Text: String;
begin
  Folder := ExpandConstant('{localappdata}\UnimodLauncher');
  if (Step <> usPostUninstall) or UninstallSilent or not DirExists(Folder) then Exit;
  Text := 'Also delete the launcher''s settings, chats and Undo backups?' + #13#10#13#10 + 'Your mods in the games and your projects stay either way.';
  if HasDisabledMods(Folder) then
    Text := Text + #13#10#13#10 + 'WARNING: some mods are disabled. Their files are only kept there and would be deleted too.';
  if MsgBox(Text, mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
    DelTree(Folder, True, True, True);
end;
